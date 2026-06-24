with open("/tmp/main.py", "r", encoding="utf-8") as f:
    content = f.read()

old = "    handlers=[logging.StreamHandler(sys.stdout)]\n)\n\n# 杩囨护鍋ュ悍妫€鏌ユ帴鍙ｇ殑 INFO 鏃ュ織锛岄檷浣庢棩蹇楀瓨鍌ㄥ帇鍔?/  class HealthCheckFilter(logging.Filter):\n    def filter(self, record):\n        msg = record.getMessage()\n        if '\"GET /api/v1/health' in msg or '\"GET /api/v1/stats' in msg:\n            return False\n        return True\n\nlogging.getLogger(\"uvicorn.access\").addFilter(HealthCheckFilter())"

new = "    handlers=[logging.StreamHandler(sys.stdout)]\n)\n\n\nclass HealthCheckFilter(logging.Filter):\n    def filter(self, record):\n        msg = record.getMessage()\n        if '\"GET /api/v1/health' in msg or '\"GET /api/v1/stats' in msg:\n            return False\n        return True\n\nlogging.getLogger(\"uvicorn.access\").addFilter(HealthCheckFilter())"

content = content.replace(old, new)

with open("/tmp/main.py", "w", encoding="utf-8") as f:
    f.write(content)

print("Fixed")
