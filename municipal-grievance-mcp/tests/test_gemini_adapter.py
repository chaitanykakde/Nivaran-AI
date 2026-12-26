from types import SimpleNamespace
import pytest
from app.gemini_adapter import function_declarations,dispatch_function


class Session:
    def __init__(self):self.calls=[]
    async def list_tools(self):
        return SimpleNamespace(tools=[SimpleNamespace(name='create_grievance',description='Register after approval',inputSchema={'type':'object'})])
    async def call_tool(self,name,args):
        self.calls.append((name,args))
        return SimpleNamespace(model_dump=lambda **kwargs:{'isError':False})


@pytest.mark.asyncio
async def test_gemini_schema_mapping_and_external_confirmation_gate():
    session=Session()
    assert (await function_declarations(session))[0]['parameters_json_schema']=={'type':'object'}
    with pytest.raises(ValueError):await dispatch_function(session,'create_grievance',{'citizen_confirmed':True})
    assert not session.calls
    await dispatch_function(session,'create_grievance',{},trusted_citizen_confirmation=True)
    assert session.calls[0][1]['citizen_confirmed'] is True
    with pytest.raises(ValueError):await dispatch_function(session,'admin_delete',{})
