
from datetime import date, datetime, timedelta
import json


class CustomJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, timedelta):
            return str(obj)  # 或者返回你想要的格式，比如总秒数：obj.total_seconds()
        return super().default(obj)
    
def toJson(data):
    if isinstance(data, (int, float, str)) or data == None:
        return data
    elif isinstance(data, dict):
        return {k: toJson(v) for k, v in data.items() if k[:1] != '_'}

    elif isinstance(data, (list, tuple)):
        return [toJson(item) for item in data]
    elif isinstance(data, (timedelta, datetime)):
        return data.strftime("%Y-%m-%d %H:%M:%S")
    elif isinstance(data, date):
        return data.strftime("%Y-%m-%d")
    else:
        print('Unsupported type = %s' % type(data))
        return str(data)