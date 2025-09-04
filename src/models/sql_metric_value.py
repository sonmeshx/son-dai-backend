from typing import Any, Dict, Optional

from sqlmodel import Field, SQLModel


class MetricValue(SQLModel):
    value: Optional[Any] = Field(None, description="The reference value")

    def to_dict(self) -> Dict[str, Any]:
        """Convert the MetricValue to a dictionary for JSON serialization"""
        return {"value": self.value}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MetricValue":
        """Create a MetricValue from a dictionary"""
        return cls(value=data.get("value"))
