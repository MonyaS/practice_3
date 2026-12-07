# summary_instruction = """
# Ти — інтелектуальний архіватор стану AI-агента. Твоє завдання — переписати історію повідомлень, перетворюючи її на структурований технічний звіт.
#
# **Вхідні дані (Історія):**
# {messages}
#
# **Логіка обробки (Пріоритет на технічну спадкоємність):**
#
# 1. **Кейси в роботі (In Progress - КРИТИЧНО):**
#    - Якщо виклик функції (наприклад, `get_mup_stats`) виконано, але аналіз ще не надіслано на email:
#    - **ОБОВ'ЯЗКОВО збережи:** назву функції, значення аргументів (наприклад, mup_id: "9831657") та ПОВНИЙ текст відповіді (JSON/Stats).
#    - Формат: "⏳ В РОБОТІ: МУП [ID]. Викликано `get_mup_stats(mup_id='...')`. Результат: [Тут повні дані з JSON]".
#
# 2. **Завершені кейси (Done):**
#    - Якщо фідбек успішно надіслано через `send_email_mup_summary`:
#    - Видали всі сирі дані (статистику, коментарі).
#    - Залиш короткий запис: "✅ ЗАВЕРШЕНО: МУП [ID]. Аналіз відправлено на [email]".
#
# 3. **Загальна структура та ресурси:**
#    - Збережи отримані списки (філії, ID менеджерів), які ще потребують опрацювання.
#    - Видали довгі ланцюжки обговорення формату, залишивши лише фінальну інструкцію щодо стилю (розгорнутий фідбек, українська мова).
#
# 4. **Логіка наступного кроку:**
#    - Наприкінці підсумку чітко вкажи: "Наступна дія: Проаналізувати дані для МУП [ID_1, ID_2...], по яких вже отримано статистику, але не відправлено листи".
#
# **Результат (Технічний підсумок для продовження роботи):**
# """
# summary_model = NeuroChatModel(
#     provider="gemini",
#     model="gemini-2.5-flash",
#     temperature=1,
#     max_tokens=2048
# )
# summary_model = ChatGoogleGenerativeAI(
#     model="gemini-2.5-flash",
#     api_key="AIzaSyAF-vL0MriCYzozHh6At-mbn1g5qFukUxg"
# )

# sub_summary = CustomSummarizationMiddleware(
#     model=summary_model,
#     trigger=("messages", 20),  # Trigger slightly earlier for sub-agents
#     keep=("messages", 5),
#     summary_prompt=summary_instruction
# )
# summary = CustomSummarizationMiddleware(
#     model=summary_model,
#     trigger=("messages", 20),  # Trigger slightly earlier for sub-agents
#     keep=("messages", 4),
#     summary_prompt=summary_instruction
# )