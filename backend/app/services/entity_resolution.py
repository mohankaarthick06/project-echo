import re


class EntityResolutionService:
    @staticmethod
    def normalize(name: str) -> str:
        return re.sub(r"\W+", "_", name.casefold()).strip("_")

    def resolve(self, name: str, entity_type: str) -> str:
        normalized = self.normalize(name)
        return f"entity_{entity_type}_{normalized}"
