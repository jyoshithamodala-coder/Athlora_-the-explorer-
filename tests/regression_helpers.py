"""Dependency-free regression checks for MySQL TIME conversion and demo phone page."""
from __future__ import annotations
import ast
import datetime
import html
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / 'backend' / 'app.py').read_text(encoding='utf-8')
tree = ast.parse(source)

# Extract mysql_time without importing Flask/PyMySQL so this test works offline.
mysql_fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'mysql_time')
ns = {'datetime': datetime}
exec(compile(ast.Module(body=[mysql_fn], type_ignores=[]), '<mysql_time_test>', 'exec'), ns)
mysql_time = ns['mysql_time']
assert mysql_time(datetime.timedelta(hours=9, minutes=30)) == datetime.time(9, 30)
assert mysql_time(datetime.time(16, 45)) == datetime.time(16, 45)
assert mysql_time('18:15:00') == datetime.time(18, 15)

# Extract the JSON provider with a tiny base-class stub and verify timedelta serialization.
provider_node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'AthloraJSONProvider')
class DefaultJSONProvider:
    @staticmethod
    def default(value):
        raise TypeError(type(value).__name__)
ns2 = {'datetime': datetime, 'Decimal': Decimal, 'DefaultJSONProvider': DefaultJSONProvider}
exec(compile(ast.Module(body=[provider_node], type_ignores=[]), '<json_provider_test>', 'exec'), ns2)
provider = ns2['AthloraJSONProvider']
assert provider.default(datetime.timedelta(hours=9, minutes=5, seconds=7)) == '09:05:07'
assert provider.default(Decimal('12.50')) == 12.5

# Extract and render the standalone phone page using a Response stub.
page_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'demo_payment_page')
class Response:
    def __init__(self, content, mimetype=None):
        self.content = content
        self.mimetype = mimetype
        self.headers = {}
ns3 = {'Decimal': Decimal, 'html': html, 'Response': Response}
exec(compile(ast.Module(body=[page_node], type_ignores=[]), '<demo_page_test>', 'exec'), ns3)
response = ns3['demo_payment_page']('Do you want to pay?', 'Confirm the booking payment.', Decimal('300.00'), 'ATH-TEST', 'random-token', True)
assert '₹300.00' in response.content
assert 'value="pay">PAY</button>' in response.content
assert 'value="dont_pay">DON&#x27;T PAY</button>' in response.content or 'value="dont_pay">DON&#x27;T PAY</button>' in response.content or "DON'T PAY" in response.content
assert 'DEMO ONLY' in response.content
assert response.headers['Cache-Control'].startswith('no-store')
print('MySQL TIME, JSON timedelta and demo phone-page regression checks passed.')
