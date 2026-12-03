class Ledger:
    def __init__(self) -> None:
        self.charges: list[int] = []

    def add_charge(self, amount: int) -> None:
        if amount <= 0:
            raise ValueError("amount must be positive")
        self.charges.append(amount)
