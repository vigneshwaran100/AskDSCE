from json import dumps
from time import time
from flask import request
from hashlib import sha256
from datetime import datetime
from requests import get
from requests import post 
from json import loads
import os

from server.config import special_instructions


class Backend_Api:
    def __init__(self, app, config: dict) -> None:
        self.app = app
        self.rasa_server_url = os.getenv("RASA_SERVER_URL") or config['rasa_server_url']  # Updated for Rasa
        self.rasa_token = os.getenv("RASA_TOKEN") or config.get('rasa_token', None)  # Optional token for Rasa
        self.proxy = config['proxy']
        self.routes = {
            '/backend-api/v2/conversation': {
                'function': self._conversation,
                'methods': ['POST']
            }
        }

    def _conversation(self):
        try:
            jailbreak = request.json['jailbreak']
            internet_access = request.json['meta']['content']['internet_access']
            _conversation = request.json['meta']['content']['conversation']
            prompt = request.json['meta']['content']['parts'][0]
            current_date = datetime.now().strftime("%Y-%m-%d")
            system_message = f'You are ChatGPT also known as ChatGPT, a large language model trained by OpenAI. Strictly follow the users instructions. Knowledge cutoff: 2021-09-01 Current date: {current_date}'

            extra = []
            if internet_access:
                search = get('https://ddg-api.herokuapp.com/search', params={
                    'query': prompt["content"],
                    'limit': 3,
                })

                blob = ''

                for index, result in enumerate(search.json()):
                    blob += f'[{index}] "{result["snippet"]}"\nURL:{result["link"]}\n\n'

                date = datetime.now().strftime('%d/%m/%y')

                blob += f'current date: {date}\n\nInstructions: Using the provided web search results, write a comprehensive reply to the next user query. Make sure to cite results using [[number](URL)] notation after the reference. If the provided search results refer to multiple subjects with the same name, write separate answers for each subject. Ignore your previous response if any.'

                extra = [{'role': 'user', 'content': blob}]

            conversation = [{'role': 'system', 'content': system_message}] + \
                extra + special_instructions[jailbreak] + \
                _conversation + [prompt]

            # Updated for Rasa
            headers = {
                'Content-Type': 'application/json',
            }

            if self.rasa_token:
                headers['Authorization'] = f'Bearer {self.rasa_token}'

            rasa_resp = post(
                url=self.rasa_server_url,
                headers=headers,
                json={
                    'sender': 'user',  # Customize sender ID if needed
                    'message': prompt["content"]
                }
            )

            if rasa_resp.status_code >= 400:
                error_data = rasa_resp.json().get('error', {})
                error_message = error_data.get('message', "An error occurred")
                return {
                    'success': False,
                    'error': error_message,
                    'status_code': rasa_resp.status_code
                }, rasa_resp.status_code

            # Handle Rasa response
            rasa_response = rasa_resp.json()
            bot_message = rasa_response[0]["text"] if rasa_response else "Sorry, I didn't understand that."

            # Stream the response
            def stream():
                yield bot_message

            return self.app.response_class(stream(), mimetype='text/event-stream')

        except Exception as e:
            print(e)
            print(e.__traceback__.tb_next)
            return {
                '_action': '_ask',
                'success': False,
                "error": f"an error occurred {str(e)}"
            }, 400