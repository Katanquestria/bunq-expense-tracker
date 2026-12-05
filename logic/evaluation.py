from dataclasses import dataclass

from logic.categories import UNCATEGORIZED


@dataclass(frozen=True)
class EvalResult:
    total: int              # how many transactions were evaluated
    answered: int           # how many got a real category (not Uncategorized)
    correct: int            # how many answers equal the label
    mistakes: tuple[int, ...]     # posiitons where an answer was given AND it was wrong

    @property
    def coverage(self) -> float | None:
        if self.total == 0:
            return None
        return self.answered / self.total

    @property
    def precision(self) -> float | None:
        if self.answered == 0:
            return None
        return self.correct / self.answered

    @property
    def accuracy(self) -> float | None:
        if self.total == 0:
            return None
        return self.correct / self.total


def evaluate(predictions: list[str], truths: list[str]) -> EvalResult:
    """Compare predicted categories with the correct ones, position by position."""
    total = len(predictions)
    answered = 0
    correct = 0
    mistakes = ()
    for i, (p, t) in enumerate(zip(predictions, truths, strict=True)):
        if p == UNCATEGORIZED or t == UNCATEGORIZED:
            continue
        answered += 1
        if p == t:
            correct += 1
            continue
        mistakes = mistakes + (i,)
    return EvalResult(total, answered, correct, mistakes)
