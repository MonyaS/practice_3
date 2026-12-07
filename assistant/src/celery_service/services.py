from celery.utils.log import get_task_logger

from apps.ai_agent.ai_agent_class import LLMAgent
from apps.messages.message_class import Message
from apps.runs.run_class import Run
from apps.threads.thread_class import Thread

logger = get_task_logger(__name__)


def logbook_analyze(**kwargs):
    """

    Args:
        **kwargs: {
        'assistant_id': 'assistant_26b7702b-b3b2-42db-a3dc-7b3834962cc8',
        'messages': ['Отримай список усіх боржників', 'Найди информауию по пользователю  Осначенко Вадім. Виведи списком все данные, которые ты по нему знаешь']
        }

    Returns:

    """
    assistant_id = kwargs.get('assistant_id')
    messages = kwargs.get('messages', [])
    if not assistant_id or not messages:
        logger.error("Missing required parameters: assistant_id and messages")
        return "Error: Missing required parameters"

    thread_data = {
        "messages": [
            {
                "role": "user",
                "content": messages[0]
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

    for message in messages[1:]:
        data_second_message = {
            "thread_id": thread.thread_id,
            "role": "user",
            "content": message
        }
        Message.create_message(data_second_message)

        run_obj = Run.add_run(data)
        LLMAgent(run_obj).invoke()

    messages_data = Message.messages_list(data)
    last_message_text = messages_data['data'][-1]["content"]
    logger.info(f"Agent says {last_message_text}")
    return f"Agent says {last_message_text}"

# "messages": [
#             "Проаналізуй роботу всіх МУП по всім філіям та відправ кожному МУП  рекомендацію на пошту за допомогою send_email_mup_summary. Зроби аналіз за 2026-05-12  "
#         ]
if __name__ == "__main__":
    logbook_analyze(**{
        "assistant_id": "assistant_62e047d6-7dc7-42a6-b3c6-aa9ed6964296",
        "messages": [
            "Проаналізуй негативны коментары за останні 7 днів."
        ]
    })
