"""Manual server-side Gemini function bridge over an authenticated MCP session.

The caller owns OAuth and visible UI consent; model arguments cannot grant consent.
"""
async def function_declarations(session) -> list[dict]:
    """Pass each item to Google Gen AI FunctionDeclaration(**item)."""
    result = await session.list_tools()
    return [{'name': tool.name, 'description': tool.description,
             'parameters_json_schema': tool.inputSchema} for tool in result.tools]


async def dispatch_function(session, name: str, arguments: dict, *, trusted_citizen_confirmation: bool = False):
    tools = await session.list_tools()
    if name not in {tool.name for tool in tools.tools}:
        raise ValueError('Unknown municipal function')
    arguments = dict(arguments)
    if name in {'create_grievance','submit_grievance_feedback'}:
        if not trusted_citizen_confirmation:
            raise ValueError('Ask the citizen to approve the reviewed draft before registration')
        arguments['citizen_confirmed'] = True
    result = await session.call_tool(name, arguments)
    return result.model_dump(mode='json')
