"""Probe buyer limits in the first practice round and market cutoffs in later ones."""


def _spec_closeness(sample: dict | None, spec: dict | None) -> float:
    """Closeness of sample to spec limits. Smallest margin to any limit first."""
    if not sample or not spec:
        return 999.0
    margins = []
    if spec.get("max_defect_pct") is not None and sample.get("defect_pct") is not None:
        margins.append(float(spec["max_defect_pct"]) - float(sample["defect_pct"]))
    if spec.get("max_moisture_pct") is not None and sample.get("moisture_pct") is not None:
        margins.append(float(spec["max_moisture_pct"]) - float(sample["moisture_pct"]))
    if spec.get("min_screen") is not None and sample.get("screen") is not None:
        margins.append(float(sample["screen"]) - float(spec["min_screen"]))
    return min(margins) if margins else 999.0


def _is_tested_in_practice(lot_id: str, spec: dict | None, rounds: list, sent_map: dict) -> bool:
    """Check if the same lot and same spec dict was already tested in a previous practice round."""
    if not lot_id or not spec:
        return False
    for r in rounds:
        if not isinstance(r, dict):
            continue
        kind = r.get("kind")
        rid = str(r.get("round_id", ""))
        if kind != "practice" and not rid.startswith("P"):
            continue
        for o in r.get("observations", []):
            if not isinstance(o, dict) or o.get("lot_id") != lot_id:
                continue
            o_spec = o.get("spec")
            if not o_spec and isinstance(sent_map, dict):
                for s_offer in sent_map.get(rid, []):
                    if (
                        isinstance(s_offer, dict)
                        and s_offer.get("lot_id") == lot_id
                        and s_offer.get("rfq_id") == o.get("rfq_id")
                    ):
                        o_spec = s_offer.get("spec")
                        break
            if isinstance(o_spec, dict) and o_spec == spec:
                return True
    return False


def practice_plan(state: dict, ctx) -> list[dict]:
    """Plan offers for a practice round (state['round']['kind'] == 'practice').

    Returns a list of final offers: {"rfq_id", "lot_id", "kg": 60, "price_per_kg"}.
    Never raises: wraps execution in try/except, appends errors to ctx.notes, and returns [].
    """
    try:
        import strategy

        rnd = state.get("round") or {}
        kind = rnd.get("kind")
        rid = str(rnd.get("round_id", ""))
        if kind != "practice" and not rid.startswith("P"):
            return []

        bag_kg = getattr(strategy, "BAG", 60)
        cap = state.get("capacity_left_kg")
        if cap is None:
            cap = 300
        slots = int(cap) // bag_kg
        if slots <= 0:
            return []

        lots = state.get("lots") or []
        rfqs = state.get("rfqs") or []
        lot_left = {l["lot_id"]: int(l.get("kg_available", 0)) for l in lots if "lot_id" in l}
        rfq_left = {r["rfq_id"]: int(r.get("kg", 0)) for r in rfqs if "rfq_id" in r}

        hyps = strategy.extract_hypotheses(state, ctx)
        failed_specs = hyps.get("failed_specs", {})

        rounds = getattr(ctx.memory, "rounds", []) if (ctx and getattr(ctx, "memory", None)) else []
        sent_map = getattr(ctx.memory, "sent", {}) if (ctx and getattr(ctx, "memory", None)) else {}
        tv_map = getattr(ctx, "tv", {}) if ctx else {}

        earlier_practice = []
        for result in rounds:
            if isinstance(result, dict) and result.get("kind") == "practice":
                if rid and str(result.get("round_id", "")) == rid:
                    break
                earlier_practice.append(result)

        offers = []
        used_pairs = set()
        note_parts = []

        # 1. One price probe per target, with bases for limits and cutoffs respectively.
        targets = [
            ("COMMERCIAL", "4", 1.10, 1.05),
            ("COMMERCIAL", "3", 1.06, 1.02),
            ("INSTANT", None, 1.00, 0.96),
            ("SPECIALTY", "1", 1.20, 1.08),
        ]

        for b_type, prefix, limit_base, cutoff_base in targets:
            if len(offers) >= slots:
                break

            matching_rfqs = []
            for rfq in rfqs:
                if rfq.get("buyer_type") != b_type:
                    continue
                buyer_name = str(rfq.get("buyer", "")).strip()
                if prefix is not None and not buyer_name.startswith(prefix):
                    continue
                if rfq_left.get(rfq["rfq_id"], 0) < bag_kg:
                    continue
                matching_rfqs.append(rfq)

            if not matching_rfqs:
                continue

            # For INSTANT (and by default if multiple), pick the RFQ with the largest kg
            chosen_rfq = max(matching_rfqs, key=lambda r: (r.get("kg", 0), str(r.get("rfq_id", ""))))

            rfq_id = chosen_rfq["rfq_id"]
            rfq_spec = chosen_rfq.get("spec")
            rfq_buyer = str(chosen_rfq.get("buyer", "")).strip()
            buyer_prefix = prefix if prefix is not None else (rfq_buyer[0] if rfq_buyer else "")

            # Lot choice: spec_margin_ok and not spec-blocked, median ctx.tv
            eligible_lots = []
            for lot in lots:
                lid = lot.get("lot_id")
                if not lid or lot_left.get(lid, 0) < bag_kg or (lid, rfq_id) in used_pairs:
                    continue
                sample = lot.get("sample")
                if not strategy.spec_margin_ok(sample, rfq_spec, b_type):
                    continue
                if strategy.is_spec_blocked(rfq_spec, failed_specs.get(lid, [])):
                    continue
                eligible_lots.append(lot)

            if not eligible_lots:
                continue

            sorted_lots = sorted(eligible_lots, key=lambda l: (tv_map.get(l["lot_id"], 0.0), str(l["lot_id"])))
            chosen_lot = sorted_lots[len(sorted_lots) // 2]
            lot_id = chosen_lot["lot_id"]

            markup = limit_base
            reason = "base"
            if earlier_practice:
                markup = cutoff_base
                reason = "cutoff"
                best_sold = 0.0
                for result in earlier_practice:
                    for obs in result.get("observations", []):
                        if not isinstance(obs, dict):
                            continue
                        status = obs.get("status")
                        if status not in ("ABOVE_LIMIT", "ACCEPTED", "PARTIAL"):
                            continue
                        buyer = str(obs.get("buyer", "")).strip()
                        if not buyer or not (buyer == rfq_buyer or (
                            buyer_prefix.isdecimal() and buyer.startswith(buyer_prefix)
                        )):
                            continue
                        prev = obs.get("markup")
                        if prev is None:
                            obs_tv = tv_map.get(obs.get("lot_id"))
                            price = obs.get("price_per_kg")
                            if not obs_tv or price is None:
                                continue
                            prev = float(price) / obs_tv
                        prev = float(prev)
                        if status == "ABOVE_LIMIT":
                            markup = min(markup, prev - 0.02)
                        else:
                            best_sold = max(best_sold, prev)
                markup = max(markup, min(best_sold, cutoff_base + 0.03))

            markup = max(0.85, min(1.30, markup))
            lot_tv = tv_map.get(lot_id, 0.0)
            if lot_tv <= 0:
                continue
            price_per_kg = round(markup * lot_tv, 2)

            offers.append({
                "rfq_id": rfq_id,
                "lot_id": lot_id,
                "kg": bag_kg,
                "price_per_kg": price_per_kg,
            })
            used_pairs.add((lot_id, rfq_id))
            lot_left[lot_id] -= bag_kg
            rfq_left[rfq_id] -= bag_kg

            m_display = f"{markup:.2f}"
            note_parts.append(f"{buyer_prefix}/{b_type} {lot_id} @{m_display} ({reason})")

        # 2. Spec tests with remaining slots
        if len(offers) < slots:
            edge_candidates = []
            for lot in lots:
                lid = lot.get("lot_id")
                if not lid or lot_left.get(lid, 0) < bag_kg:
                    continue
                sample = lot.get("sample")
                for rfq in rfqs:
                    rfq_id = rfq.get("rfq_id")
                    if not rfq_id or rfq_left.get(rfq_id, 0) < bag_kg:
                        continue
                    if (lid, rfq_id) in used_pairs:
                        continue
                    rfq_spec = rfq.get("spec")
                    b_type = rfq.get("buyer_type", "COMMERCIAL")

                    # spec_ok True but spec_margin_ok False
                    if not strategy.spec_ok(sample, rfq_spec):
                        continue
                    if strategy.spec_margin_ok(sample, rfq_spec, b_type):
                        continue

                    # not already blocked or tested in a previous practice round
                    if strategy.is_spec_blocked(rfq_spec, failed_specs.get(lid, [])):
                        continue
                    if _is_tested_in_practice(lid, rfq_spec, rounds, sent_map):
                        continue

                    closeness = _spec_closeness(sample, rfq_spec)
                    edge_candidates.append((closeness, lot, rfq))

            # Sort by how close the sample is to the spec limits (smallest margin first)
            edge_candidates.sort(key=lambda item: (item[0], item[1]["lot_id"], item[2]["rfq_id"]))

            anchor_markups = getattr(strategy, "MARKUP", {})
            for _, lot, rfq in edge_candidates:
                if len(offers) >= slots:
                    break
                lid = lot["lot_id"]
                rfq_id = rfq["rfq_id"]
                if lot_left.get(lid, 0) < bag_kg or rfq_left.get(rfq_id, 0) < bag_kg:
                    continue
                if (lid, rfq_id) in used_pairs:
                    continue

                b_type = rfq.get("buyer_type", "COMMERCIAL")
                markup = anchor_markups.get(b_type, 1.00)
                lot_tv = tv_map.get(lid, 0.0)
                if lot_tv <= 0:
                    continue
                price_per_kg = round(markup * lot_tv, 2)

                offers.append({
                    "rfq_id": rfq_id,
                    "lot_id": lid,
                    "kg": bag_kg,
                    "price_per_kg": price_per_kg,
                })
                used_pairs.add((lid, rfq_id))
                lot_left[lid] -= bag_kg
                rfq_left[rfq_id] -= bag_kg

                rfq_buyer = str(rfq.get("buyer", "")).strip()
                buyer_prefix = rfq_buyer[0] if rfq_buyer else ""
                m_display = f"{markup:.2f}"
                note_parts.append(f"{buyer_prefix}/{b_type} {lid} @{m_display} (spec_test)")

        # 3. Record one note per round
        if note_parts and ctx is not None and getattr(ctx, "notes", None) is not None and isinstance(ctx.notes, list):
            note_line = f"practice: {', '.join(note_parts)}"
            if note_line not in ctx.notes:
                ctx.notes.append(note_line)

        return offers

    except Exception as e:
        if ctx is not None and getattr(ctx, "notes", None) is not None and isinstance(ctx.notes, list):
            ctx.notes.append(f"practice_plan error: {e}")
        return []
