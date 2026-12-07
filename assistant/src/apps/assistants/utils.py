from config import ORDER_FOR_PROMPTS


def get_assistant_language(assistant):
    """
    Get assistant language for thread, if language
    Args:
        assistant:

    Returns:

    """

    if len(assistant.prompts) == 1:
        return assistant.prompts[0]
    priority_map = {lang: i for i, lang in enumerate(ORDER_FOR_PROMPTS)}
    # Order all prompts due to ORDER_FOR_PROMPTS and base on alphabet
    prompts = sorted(
        assistant.prompts,
        key=lambda x: (
            priority_map.get(x.language, 999),
            x.language
        )
    )
    return prompts[0]
