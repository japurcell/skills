from billing.ledger import Ledger


def import_upload(upload_id: str, rows: list[int], ledger: Ledger) -> None:
    for amount in rows:
        ledger.add_charge(amount)
