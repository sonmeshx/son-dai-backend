import re
from typing import Optional

#TODO: replace with library
def is_valid_identifier(identifier: str) -> bool:
    """
    Validate if a string is a safe SQL identifier (table name, column name, etc.)
    
    Args:
        identifier: The identifier to validate
        
    Returns:
        True if the identifier is safe, False otherwise
    """
    # Basic rules for SQL identifiers:
    # 1. Must start with a letter or underscore
    # 2. Can contain letters, numbers, and underscores
    # 3. No spaces or special characters
    # 4. Not empty
    # 5. Not too long (reasonable limit)
    if not identifier or len(identifier) > 64:
        return False
        
    # Allow dots for qualified names (e.g., schema.table)
    parts = identifier.split('.')
    
    # Check each part separately
    pattern = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')
    return all(bool(pattern.match(part)) for part in parts)

def sanitize_identifier(identifier: str) -> Optional[str]:
    """
    Attempt to sanitize a SQL identifier by removing or replacing unsafe characters.
    Returns None if the identifier cannot be safely sanitized.
    
    Args:
        identifier: The identifier to sanitize
        
    Returns:
        Sanitized identifier or None if cannot be safely sanitized
    """
    if not identifier:
        return None
        
    # Split on dots to handle qualified names
    parts = identifier.split('.')
    
    # Sanitize each part
    sanitized_parts = []
    for part in parts:
        # Remove any character that's not alphanumeric or underscore
        sanitized = re.sub(r'[^a-zA-Z0-9_]', '', part)
        
        # Ensure it starts with a letter or underscore
        if not sanitized or not re.match(r'^[a-zA-Z_]', sanitized):
            sanitized = f'_{sanitized}'
            
        # If after sanitization it's empty or just underscores, it's invalid
        if not sanitized or not re.sub(r'_', '', sanitized):
            return None
            
        sanitized_parts.append(sanitized)
        
    return '.'.join(sanitized_parts)

def validate_table_name(table_name: str) -> Optional[str]:
    """
    Validate and potentially sanitize a table name.
    
    Args:
        table_name: The table name to validate
        
    Returns:
        Validated table name or None if invalid
    """
    if not table_name:
        return None
        
    # Handle qualified names (catalog.schema.table)
    parts = table_name.split('.')
    
    # Validate each part
    if not all(is_valid_identifier(part) for part in parts):
        # Try to sanitize
        sanitized = sanitize_identifier(table_name)
        if not sanitized:
            return None
        return sanitized
        
    return table_name

def validate_column_name(column_name: str) -> Optional[str]:
    """
    Validate and potentially sanitize a column name.
    More strict than table name validation.
    
    Args:
        column_name: The column name to validate
        
    Returns:
        Validated column name or None if invalid
    """
    if not column_name:
        return None
        
    # For columns, we don't allow qualified names
    if '.' in column_name:
        return None
        
    if not is_valid_identifier(column_name):
        # Try to sanitize
        sanitized = sanitize_identifier(column_name)
        if not sanitized or '.' in sanitized:
            return None
        return sanitized
        
    return column_name 