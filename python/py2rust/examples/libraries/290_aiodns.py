# Локальная имитация A-записи: реальный DNS не используется.
# Вызываем настоящий API aiodns в Python, а Py2Rust реализует проверенный локальный профиль.
import asyncio
import aiodns
import pycares
import warnings
from unittest.mock import Mock, patch

async def demo():
    channel = Mock()
    channel.query.side_effect = lambda name, qtype, callback: callback(pycares.DNSResult([pycares.DNSRecord(name, pycares.QUERY_TYPE_A, pycares.QUERY_CLASS_IN, 60, pycares.ARecordData('192.0.2.1')), pycares.DNSRecord(name, pycares.QUERY_TYPE_A, pycares.QUERY_CLASS_IN, 4294967295, pycares.ARecordData('198.51.100.2'))], [], []), None)
    with patch.object(aiodns.DNSResolver, "_make_channel", return_value=(False, channel)):
        resolver = aiodns.DNSResolver()
        result = await resolver.query('demo.invalid', "A")
        print(len(result))
        for record in result:
            print(record.host, record.ttl)
        await resolver.close()
    channel.query.assert_called_once()
    channel.cancel.assert_called_once()
    channel.close.assert_called_once()

warnings.simplefilter("ignore", DeprecationWarning)
asyncio.run(demo())
# Результат:
# 2
# 192.0.2.1 60
# 198.51.100.2 4294967295
