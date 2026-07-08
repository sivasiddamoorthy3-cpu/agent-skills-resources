#!/usr/bin/env python
import os
import sys
import traceback
import warnings
import ssl
import urllib3
import httpx

from datetime import datetime

from dcm_scale.crew import DcmScale
# from dcm_scale.tools.teams_alert_tool import send_teams_alert

warnings.filterwarnings("ignore", category=SyntaxWarning, module="pysbd")

# Disable SSL verification for corporate environment
if os.getenv('SSL_VERIFY', 'true').lower() == 'false':
    ssl._create_default_https_context = ssl._create_unverified_context
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    
    # Monkey patch httpx to disable SSL verification
    original_client_init = httpx.Client.__init__
    def patched_client_init(self, *args, **kwargs):
        kwargs['verify'] = False
        return original_client_init(self, *args, **kwargs)
    httpx.Client.__init__ = patched_client_init

# Configure OpenAI client for Dell gateway
if os.getenv('OPENAI_API_BASE'):
    os.environ['OPENAI_BASE_URL'] = os.getenv('OPENAI_API_BASE')

# This main file is intended to be a way for you to run your
# crew locally, so refrain from adding unnecessary logic into this file.
# Replace with inputs you want to test with, it will automatically
# interpolate any tasks and agents information

def run():
    """
    Run the crew.
    """
    # inputs = {
    #     'namespace': '<your-namespace>',
    #     'pod': '<your-pod>',
    #     'container': '<your-container>',
    #     'cluster': '<your-cluster>',
    #     'duration': '<your-duration>',
    # }

    try:
        print(f"Starting DcmScale crew at {datetime.utcnow().isoformat()}Z")
        DcmScale().crew().kickoff()
    except Exception as e:
        raise Exception(f"An error occurred while running the crew: {e}")
        