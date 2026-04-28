from abc import ABC, abstractmethod
from typing import List
from models import Student


class BaseStorage(ABC):
    @abstractmethod
    def save(self, students: List[Student]) -> bool:
        pass

    @abstractmethod
    def load(self) -> List[Student]:
        pass
