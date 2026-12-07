from celery.utils.log import get_task_logger

from apps.ai_agent.ai_agent_class import LLMAgent
from apps.messages.message_class import Message
from apps.runs.run_class import Run
from apps.threads.thread_class import Thread

logger = get_task_logger(__name__)


def get_ai_message(data):
    messages_data = Message.messages_list(data)
    last_message_text = messages_data['data'][-1]["content"]
    return last_message_text


def test_chat():
    assistant_id = "assistant_a98fb50d-b745-4beb-9825-52eb7132de4e"

    thread_data = {
        "messages": [
            {
                "role": "user",
                "content": "Почни розмову з користувачем. Привітайся з ним."
            }
        ]
    }
    thread = Thread.create_thread(thread_data)
    data = {
        "assistant_id": assistant_id,
        "thread_id": thread.thread_id
    }
    run_obj = Run.add_run(data)
    LLMAgent(run_obj).invoke()
    print(f"Ai agent:{get_ai_message(data)}")
    while True:
        user_input = input("You: ")
        data_second_message = {
            "thread_id": thread.thread_id,
            "role": "user",
            "content": user_input
        }
        Message.create_message(data_second_message)

        run_obj = Run.add_run(data)
        LLMAgent(run_obj).invoke()

        print(f"Ai agent:{get_ai_message(data)}")

if __name__ == "__main__":
    test_chat()
    # assistant_6428f8f0-0771-480b-9251-690e1f612199
