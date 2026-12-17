from streamlit.testing.v1 import AppTest
from unittest.mock import patch
import agent
original=agent.connect
with patch('agent.connect',lambda:original(':memory:')):
    a=AppTest.from_file('app.py',default_timeout=90).run()
    a.toggle[0].set_value(False).run()
    a.button[0].click().run()
    assert not a.exception and a.metric[0].value=='Issue Refund'
    for page in ['Metrics','Failures','Cost & latency','Human review']:
        a.sidebar.radio[0].set_value(page).run()
        assert not a.exception,page
print('All dashboard pages passed')
