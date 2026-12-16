from app.services.sarvam_service import build_messages

history = [
    {"role": "user", "content": "Do you provide braces?"},
    {"role": "assistant", "content": "Yes, we provide braces treatment."},
    {"role": "user", "content": "What are your working hours?"}
]

messages = build_messages(history)

for message in messages:
    print(f"\n{message['role'].upper()}:")
    print(message["content"])