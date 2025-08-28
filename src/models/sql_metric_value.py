from typing import Optional

from sqlmodel import Field, SQLModel


class MetricValue(SQLModel):
    metric_name: str = Field(
        ...,
        description='Name of the reference metric (e.g., "Yesterday", "Target 90%")',
    )
    metric_id: Optional[int] = Field(None, description="ID of the reference metric")
    value: Optional[float] = Field(None, description="The reference value")
