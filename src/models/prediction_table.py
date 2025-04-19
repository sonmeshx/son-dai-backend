from pydantic import BaseModel

class PredictionTable(BaseModel):
    """
    Configuration for a prediction table linked to a Tile.
    """
    table_name: str
    date_column: str
    value_column: str

    model_config = {
        "populate_by_name": True,
        "extra": "ignore",
    } 