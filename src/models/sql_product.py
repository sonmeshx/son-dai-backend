from sqlmodel import Field, SQLModel


# TODO: replace with API call to dai-backend
class Product(SQLModel, table=True):
    id: int = Field(primary_key=True)
    organization_id: int
    urn: str
    label: str
    description: str
