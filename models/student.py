class Student:
    def __init__(self, student_id: str, name: str, age: int, score: float):
        self._student_id = student_id
        self._name = name
        self._age = age
        self._score = score

    @property
    def student_id(self):
        return self._student_id

    @property
    def name(self):
        return self._name

    @name.setter
    def name(self, value):
        self._name = value

    @property
    def age(self):
        return self._age

    @age.setter
    def age(self, value):
        if value > 0:
            self._age = value
        else:
            raise ValueError("年龄必须大于0")

    @property
    def score(self):
        return self._score

    @score.setter
    def score(self, value):
        if 0 <= value <= 100:
            self._score = value
        else:
            raise ValueError("成绩必须在0-100之间")

    def to_dict(self):
        return {
            "student_id": self._student_id,
            "name": self._name,
            "age": self._age,
            "score": self._score
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            student_id=data["student_id"],
            name=data["name"],
            age=data["age"],
            score=data["score"]
        )

    def __str__(self):
        return f"学号: {self._student_id}, 姓名: {self._name}, 年龄: {self._age}, 成绩: {self._score}"

    def __repr__(self):
        return f"Student('{self._student_id}', '{self._name}', {self._age}, {self._score})"
