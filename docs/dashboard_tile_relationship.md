# Dashboard-Tile Many-to-Many Relationship

## Overview

The system implements a many-to-many relationship between dashboards and tiles through a junction table called `DashboardTile`. This design allows:

- **A dashboard to contain multiple tiles** - Each dashboard can have multiple tiles displayed
- **A tile to be used in multiple dashboards** - The same tile can appear in different dashboards
- **Position and layout metadata** - Each dashboard-tile combination stores position, size, and configuration
- **Flexible tile reuse** - Tiles can be shared across multiple dashboards without duplication

## Database Schema

### Core Tables

#### Dashboard Table
```sql
CREATE TABLE dashboards (
    id SERIAL PRIMARY KEY,
    name VARCHAR NOT NULL,
    description TEXT,
    is_public BOOLEAN DEFAULT FALSE,
    image_url VARCHAR,
    thumbnail_url VARCHAR,
    color VARCHAR,
    manual_order INTEGER,
    tags TEXT[],
    meta JSONB,
    owner_id INTEGER REFERENCES users(id),
    organization_id INTEGER REFERENCES organizations(id),
    created_at TIMESTAMP DEFAULT NOW()
);
```

#### Tile Table
```sql
CREATE TABLE tiles (
    id SERIAL PRIMARY KEY,
    name VARCHAR NOT NULL,
    description TEXT,
    config JSONB,
    refresh_interval INTEGER,
    product_name VARCHAR,
    reference_metrics JSONB,
    change_direction VARCHAR,
    glow_metric VARCHAR,
    is_derived BOOLEAN DEFAULT FALSE,
    parent_tile_id VARCHAR,
    dimension_value VARCHAR,
    created_by INTEGER,
    meta JSONB,
    organization_id INTEGER REFERENCES organizations(id),
    tags JSONB,
    created_at TIMESTAMP DEFAULT NOW()
);
```

#### DashboardTile Junction Table
```sql
CREATE TABLE dashboard_tiles (
    id SERIAL PRIMARY KEY,
    dashboard_id INTEGER REFERENCES dashboards(id),
    tile_id INTEGER REFERENCES tiles(id),
    title VARCHAR NOT NULL,
    tile_type VARCHAR NOT NULL,
    position_x INTEGER NOT NULL,
    position_y INTEGER NOT NULL,
    width INTEGER DEFAULT 1,
    height INTEGER DEFAULT 1,
    config JSONB,
    created_at TIMESTAMP DEFAULT NOW()
);
```

## Model Relationships

### Dashboard Model
```python
class Dashboard(DashboardBase, table=True):
    __tablename__ = "dashboards"
    
    id: int = Field(primary_key=True)
    owner_id: int = Field(foreign_key="users.id")
    organization_id: Optional[int] = Field(default=None, foreign_key="organizations.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now())
    
    # Relationships
    owner: User = Relationship(back_populates="dashboards")
    organization: Optional[Organization] = Relationship(back_populates="dashboards")
    tiles: List["DashboardTile"] = Relationship(back_populates="dashboard")
    
    @computed_field
    @property
    def tile_count(self) -> int:
        """Number of tiles in this dashboard"""
        return len(self.tiles) if self.tiles else 0
    
    def has_tile(self, tile_id: int) -> bool:
        """Check if a specific tile is present"""
        return any(tile.tile_id == tile_id for tile in self.tiles) if self.tiles else False
    
    def get_tile_position(self, tile_id: int) -> Optional[tuple[int, int]]:
        """Get tile position in dashboard"""
        for tile in self.tiles or []:
            if tile.tile_id == tile_id:
                return (tile.position_x, tile.position_y)
        return None
```

### Tile Model
```python
class Tile(TileBase, table=True):
    __tablename__ = "tiles"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now())
    
    # Relationships
    organization: Optional[Organization] = Relationship(back_populates="tiles")
    dashboard_tiles: List["DashboardTile"] = Relationship(back_populates="tile")
    
    @computed_field
    @property
    def dashboard_count(self) -> int:
        """Number of dashboards using this tile"""
        return len(self.dashboard_tiles) if self.dashboard_tiles else 0
    
    def get_dashboard_ids(self) -> List[int]:
        """Get all dashboard IDs where this tile is used"""
        return [dt.dashboard_id for dt in self.dashboard_tiles] if self.dashboard_tiles else []
    
    def is_used_in_dashboard(self, dashboard_id: int) -> bool:
        """Check if tile is used in specific dashboard"""
        return any(dt.dashboard_id == dashboard_id for dt in self.dashboard_tiles) if self.dashboard_tiles else False
```

### DashboardTile Junction Model
```python
class DashboardTile(DashboardTileBase, table=True):
    __tablename__ = "dashboard_tiles"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    dashboard_id: int = Field(foreign_key="dashboards.id")
    tile_id: int = Field(foreign_key="tiles.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now())
    
    # Relationships
    dashboard: Dashboard = Relationship(back_populates="tiles")
    tile: Tile = Relationship(back_populates="dashboard_tiles")
```

## Key Benefits

### 1. **Flexibility**
- Tiles can be reused across multiple dashboards
- Dashboards can have any number of tiles
- Easy to add/remove tiles from dashboards

### 2. **Layout Management**
- Each dashboard-tile combination stores position (x, y)
- Supports different sizes (width, height)
- Custom configuration per dashboard context

### 3. **Performance**
- Efficient queries using foreign key relationships
- Computed fields for common operations
- Proper indexing on junction table

### 4. **Data Integrity**
- Foreign key constraints ensure referential integrity
- Cascade options can be configured for deletions
- Timestamps track when relationships are created

## Common Operations

### Adding a Tile to a Dashboard
```python
# Create a new dashboard-tile relationship
dashboard_tile = DashboardTile(
    dashboard_id=dashboard.id,
    tile_id=tile.id,
    title="Sales Metric",
    tile_type="metric",
    position_x=0,
    position_y=0,
    width=2,
    height=1
)
```

### Getting All Tiles in a Dashboard
```python
# Access tiles through the relationship
dashboard = await get_dashboard(dashboard_id)
tiles = dashboard.tiles  # List of DashboardTile objects
```

### Getting All Dashboards Using a Tile
```python
# Access dashboards through the relationship
tile = await get_tile(tile_id)
dashboard_tiles = tile.dashboard_tiles  # List of DashboardTile objects
dashboard_ids = tile.get_dashboard_ids()  # List of dashboard IDs
```

### Checking Relationships
```python
# Check if tile exists in dashboard
if dashboard.has_tile(tile_id):
    position = dashboard.get_tile_position(tile_id)
    print(f"Tile found at position {position}")

# Check if tile is used in dashboard
if tile.is_used_in_dashboard(dashboard_id):
    print("Tile is used in this dashboard")
```

## Best Practices

### 1. **Use Junction Table for Metadata**
- Store dashboard-specific tile information in `DashboardTile`
- Keep tile configuration in the `Tile` table
- Use the junction table for layout and positioning

### 2. **Leverage Computed Fields**
- Use `tile_count` and `dashboard_count` for display
- Avoid manual counting in application code
- Let the database handle relationship counting

### 3. **Efficient Queries**
- Use foreign key relationships for joins
- Leverage computed fields for common operations
- Consider adding indexes on frequently queried fields

### 4. **Data Consistency**
- Always use the junction table for dashboard-tile relationships
- Maintain referential integrity with foreign keys
- Use transactions for complex operations involving multiple tables

## Migration Considerations

When implementing this relationship in an existing system:

1. **Create the junction table** with proper foreign key constraints
2. **Migrate existing data** from any previous one-to-many relationships
3. **Update application code** to use the new relationship structure
4. **Add database indexes** for performance optimization
5. **Test thoroughly** to ensure data integrity is maintained

This many-to-many relationship provides a robust foundation for building flexible dashboard systems where tiles can be shared and reused across multiple dashboards while maintaining proper data organization and performance.
