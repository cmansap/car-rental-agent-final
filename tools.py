from models import QuoteRequest
from api_client import get_rental, get_quote
from knowledge import search_policy

def schema(name, description, properties, required):
    return {'type':'function','function':{'name':name,'description':description,'parameters':{'type':'object','properties':properties,'required':required,'additionalProperties':False}}}

TOOLS = [
    schema('get_rental','Look up an existing rental',{'rental_id':{'type':'string'}},['rental_id']),
    schema('search_policy','Retrieve rental policy',{'topic':{'type':'string','enum':['extension','cancellation']}},['topic']),
    schema('get_quote','Get a quote, not a transaction. For cancellation days must be zero.',{'rental_id':{'type':'string'},'action':{'type':'string','enum':['extension','cancellation']},'days':{'type':'integer','minimum':0,'maximum':7}},['rental_id','action','days'])
]

def execute(name, args):
    if name == 'get_rental':
        return get_rental(**args)
    if name == 'search_policy':
        return search_policy(**args)
    if name == 'get_quote':
        return get_quote(QuoteRequest.model_validate(args))
    raise ValueError('Unknown tool')
