with open("/tmp/qr.py", "r", encoding="utf-8") as f:
    content = f.read()

# Fix: the triple-quote closing merged with "对话历史："
# Replace the corrupted line with proper separate lines
content = content.replace(
    '"}"""对话历史：',
    '"}"""\n\n        if history_text:\n            user_prompt = f"""对话历史：'
)

with open("/tmp/qr.py", "w", encoding="utf-8") as f:
    f.write(content)

print("Fixed")
