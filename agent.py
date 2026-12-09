import json
import logging
from uuid import uuid4
from config import MODEL
from prompts import SYSTEM_PROMPT
from tools import TOOLS, execute
from models import Quote
from api_client import commit_quote, transaction_status, APIError

logger = logging.getLogger(__name__)

class Agent:
    def __init__(self, client=None):
        if client is None:
            from openai import OpenAI
            client = OpenAI(timeout=20, max_retries=1)
        self.client = client
        self.messages = [{'role': 'system', 'content': SYSTEM_PROMPT}]
        self.pending = None
        self.session = uuid4().hex[:8]
        self.uncertain = False

    def remember(self, message, answer):
        self.messages.extend([{'role':'user','content':message}, {'role':'assistant','content':answer}])
        return answer

    def describe(self, q):
        extra = f' New return date: {q.new_return_date}.' if q.new_return_date else ''
        return f'Quote for {q.action} of {q.rental_id}: ${q.cost}.{extra} Type CONFIRM to proceed, NO to decline, or CHANGE to start over. Type QUOTE to review.'

    def confirm(self, q):
        try:
            result = commit_quote(q.quote_id)
        except APIError as exc:
            if exc.status in (404, 409, 410, 422):
                return 'Quote no longer valid. Please request a new quote.'
            result = None
        except Exception:
            result = None
        if result is None:
            try:
                status = transaction_status(q.quote_id)
                result = status.result if status.status == 'success' else None
            except Exception:
                result = None
        if result is None or (result.rental_id, result.action, result.cost) != (q.rental_id, q.action, q.cost):
            self.uncertain = True
            logger.warning('session=%s transaction outcome uncertain', self.session)
            return 'Unable to verify completion. Contact human support before attempting another transaction.'
        logger.info('session=%s transaction completed action=%s', self.session, result.action)
        return f'Success: {result.action} completed for {result.rental_id}. Fee: ${result.cost}.'

    def respond(self, message):
        logger.info('session=%s customer turn', self.session)
        command = message.strip().lower()
        if self.uncertain:
            return 'Previous transaction outcome is uncertain. Contact human support before making changes.'
        if self.pending is not None:
            q = self.pending
            if command == 'confirm':
                self.pending = None
                answer = self.confirm(q)
            elif command in ('no', 'decline', 'change', 'cancel quote'):
                self.pending = None
                answer = 'Quote discarded. No transaction was submitted. Please make a new request.'
            elif command == 'quote' or command in ('what is the cost?', 'is that the total additional cost?'):
                answer = self.describe(q)
            else:
                # Ambiguous input invalidates the old authorization rather than risking stale consent.
                self.pending = None
                answer = 'Quote discarded for safety. Please restate your request or question.'
            return self.remember(message, answer)
        if command == 'confirm':
            return self.remember(message, 'No pending quote. Please request a new quote first.')
        self.messages.append({'role':'user','content':message})
        for _ in range(6):
            try:
                response = self.client.chat.completions.create(model=MODEL, messages=self.messages, tools=TOOLS, temperature=0, parallel_tool_calls=False)
                msg = response.choices[0].message
            except Exception:
                logger.warning('session=%s LLM unavailable', self.session)
                self.messages = [{'role':'system','content':SYSTEM_PROMPT}]
                return 'AI service unavailable. Please try again later.'
            self.messages.append(msg.model_dump(exclude_none=True))
            if not msg.tool_calls:
                return msg.content or 'Please contact human support.'
            quote = None
            for call in msg.tool_calls:
                try:
                    logger.info('session=%s tool=%s', self.session, call.function.name if call.function.name in ('get_rental', 'search_policy', 'get_quote') else 'unknown')
                    result = execute(call.function.name, json.loads(call.function.arguments))
                    if isinstance(result, Quote):
                        quote = result
                        result = result.model_dump()
                except Exception as exc:
                    logger.warning('session=%s tool failed type=%s', self.session, type(exc).__name__)
                    result = {'error': str(exc) if isinstance(exc, APIError) else 'Invalid tool input or backend response'}
                self.messages.append({'role':'tool','tool_call_id':call.id,'content':json.dumps(result)})
            if quote:
                self.pending = quote
                answer = self.describe(quote)
                self.messages.append({'role':'assistant','content':answer})
                return answer
        answer = 'Tool limit reached. Please contact human support.'
        self.messages.append({'role':'assistant','content':answer})
        return answer

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')
    logging.getLogger('httpx').setLevel(logging.WARNING)
    agent = Agent()
    print('Rental support (demo customer C101). Type exit to quit.')
    while True:
        try:
            message = input('Customer: ')
        except (EOFError, KeyboardInterrupt):
            break
        if message.lower().strip() == 'exit':
            break
        print('Agent:', agent.respond(message))
