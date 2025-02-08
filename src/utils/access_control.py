from typing import List

def has_access(user_roles: List[str], required_roles: List[str]) -> bool:
    # Check if user has any of the required roles
    return any(role in user_roles for role in required_roles)

def has_org_unit_access(user_org_units: List[str], required_org_units: List[str]) -> bool:
    # Check if user belongs to any of the required organizational units
    return any(unit in user_org_units for unit in required_org_units) 