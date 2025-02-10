from fastapi import APIRouter, HTTPException, Depends
from odmantic import AIOEngine
from models.organization import Domain
from typing import List
from async_mongo_client import engine

router = APIRouter()

@router.post("/domains/", response_model=Domain)
async def create_domain(domain: Domain):
    await engine.save(domain)
    return domain

@router.get("/domains/", response_model=List[Domain])
async def list_domains():
    return await engine.find(Domain)

@router.get("/domains/{domain_id}", response_model=Domain)
async def get_domain(domain_id: str):
    domain = await engine.find_one(Domain, Domain.id == domain_id)
    if domain is None:
        raise HTTPException(status_code=404, detail="Domain not found")
    return domain

@router.put("/domains/{domain_id}", response_model=Domain)
async def update_domain(domain_id: str, domain_data: Domain):
    domain = await engine.find_one(Domain, Domain.id == domain_id)
    if domain is None:
        raise HTTPException(status_code=404, detail="Domain not found")
    domain.name = domain_data.name
    domain.organization_id = domain_data.organization_id
    domain.org_unit_id = domain_data.org_unit_id
    await engine.save(domain)
    return domain

@router.delete("/domains/{domain_id}", response_model=Domain)
async def delete_domain(domain_id: str):
    domain = await engine.find_one(Domain, Domain.id == domain_id)
    if domain is None:
        raise HTTPException(status_code=404, detail="Domain not found")
    await engine.delete(domain)
    return domain 