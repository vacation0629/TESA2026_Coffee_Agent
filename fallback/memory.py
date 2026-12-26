"""Keep confirmed offers and cleared rounds together through restarts."""
import json
from collections import defaultdict
from pathlib import Path


def round_key(round_info: dict) -> tuple[str, str]:
    return round_info.get("kind", "real"), round_info["round_id"]


class Memory:
    def __init__(self, path: Path | str | None, fresh: bool = False):
        self.path = Path(path) if path is not None else None
        data = {}
        if not fresh and self.path and self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass  # A damaged old file cannot make a live offer invalid.
        self.sent: dict = data.get("sent", {})
        self.rounds: list = data.get("rounds", [])
        if fresh and self.path and self.path.exists():
            self.save()

    def save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps({"sent": self.sent, "rounds": self.rounds},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
        temp.replace(self.path)

    def record_sent(self, round_id: str, offers: list[dict], state: dict, tv: dict) -> None:
        rfqs = {rfq["rfq_id"]: rfq for rfq in state["rfqs"]}
        rows = []
        for offer in offers:
            rfq = rfqs.get(offer["rfq_id"], {})
            estimate = tv.get(offer["lot_id"])
            rows.append({
                **offer,
                "buyer_type": rfq.get("buyer_type"),
                "buyer_id": rfq.get("buyer_id"),
                "buyer": rfq.get("buyer"),
                "spec": rfq.get("spec"),
                "markup": round(offer["price_per_kg"] / estimate, 4) if estimate else None,
            })
        self.sent[round_id] = rows
        self.save()

    def observations(self, results: dict) -> list[dict]:
        if "observations" in results:
            return results["observations"]
        sent = self.sent.get(results["round_id"], [])
        confirmed = {o["offer_id"]: o for o in sent if o.get("offer_id")}
        legacy = {(o["rfq_id"], o["lot_id"]): o for o in sent if not o.get("offer_id")}
        market = {row["rfq_id"]: row for row in results.get("market_summary", [])}
        rows = []
        for offer in results.get("my_offers", []):
            rfq = market.get(offer["rfq_id"], {})
            meta = confirmed.get(offer.get("offer_id")) or legacy.get((offer["rfq_id"], offer["lot_id"]), {})
            rows.append({
                **meta,
                **offer,
                "buyer_type": meta.get("buyer_type") or rfq.get("buyer_type"),
                "buyer": meta.get("buyer") or rfq.get("buyer"),
            })
        return rows

    def record_results(self, results: dict | None) -> bool:
        if not results or not results.get("round_id"):
            return False
        if any(round_key(r) == round_key(results) for r in self.rounds):
            return False
        self.rounds.append({**results, "observations": self.observations(results)})
        self.save()
        return True

    def summary(self, last: int = 3) -> str:
        lines = []
        for results in self.rounds[-last:]:
            outcomes = defaultdict(int)
            fills = defaultdict(lambda: [0, 0])
            for offer in self.observations(results):
                buyer_type = offer.get("buyer_type") or "unknown"
                outcomes[buyer_type, offer["status"]] += 1
            for rfq in results.get("market_summary", []):
                fills[rfq["buyer_type"]][0] += rfq["bought_kg"]
                fills[rfq["buyer_type"]][1] += rfq["wanted_kg"]
            ours = ", ".join(f"{kind} {status}:{n}" for (kind, status), n in sorted(outcomes.items()))
            market = ", ".join(f"{kind} {bought / max(1, wanted):.0%}" for kind, (bought, wanted) in sorted(fills.items()))
            lines.append(f"{results['round_id']} own {ours or 'none'} | market fill {market or 'n/a'}")
        return "\n".join(lines) or "None yet."
