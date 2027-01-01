"""Profile-scoped, host-authenticated read and live-control API. No launch or approval endpoint."""
import importlib.util
from pathlib import Path
from fastapi import APIRouter, HTTPException, Response
from hermes_constants import get_hermes_home
from pydantic import BaseModel, Field

_spec=importlib.util.spec_from_file_location("fb_local_store",Path(__file__).resolve().parents[1]/"store.py")
store=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(store)
router=APIRouter()

class Control(BaseModel):
    session:str=Field(min_length=1,max_length=512)
    run:str=Field(min_length=1,max_length=64)
    job:str=Field(min_length=1,max_length=64)
    op:str=Field(min_length=1,max_length=16)
    message:str=Field(default="",max_length=1200)

@router.get("/state")
def state(response: Response, session: str="", run:str=""):
    response.headers["Cache-Control"]="no-store"
    try:
        view=store.Store(get_hermes_home()).snapshot(session,run)
        view["steeringWindow"]=True
        view["projectScope"]=True
        return view
    except store.Refused as e:
        raise HTTPException(409,str(e)) from None

@router.post("/control")
def control(data: Control):
    try:
        return store.Store(get_hermes_home()).control(data.session,data.run,data.job,data.op,data.message)
    except store.Refused as e:
        raise HTTPException(409,str(e)) from None
