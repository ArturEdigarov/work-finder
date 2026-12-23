"""Bot messages. Locale comes from the linked account, else from Telegram's language_code."""

TEXTS: dict[str, dict[str, str]] = {
    "profile_ready": {
        "ru": "✅ Профиль готов: {facts} фактов из твоего Lebenslauf. Проверить и поправить можно на сайте во вкладке «Профиль».",
        "uk": "✅ Профіль готовий: {facts} фактів із твого Lebenslauf. Перевірити й виправити можна на сайті у вкладці «Профіль».",
        "de": "✅ Profil fertig: {facts} Fakten aus deinem Lebenslauf. Prüfen und korrigieren kannst du sie auf der Website unter „Profil“.",
        "en": "✅ Profile ready: {facts} facts from your CV. You can review and fix them on the website under “Profile”.",
    },
    "questions_intro": {
        "ru": "Пара вопросов, чтобы точнее подбирать вакансии (осталось: {count}). Отвечай обычным сообщением.",
        "uk": "Кілька питань, щоб точніше підбирати вакансії (залишилось: {count}). Відповідай звичайним повідомленням.",
        "de": "Ein paar Fragen, damit die Stellen besser passen (offen: {count}). Antworte einfach mit einer Nachricht.",
        "en": "A few questions so the jobs fit better ({count} left). Just reply with a message.",
    },
    "question": {
        "ru": "❓ {question}",
        "uk": "❓ {question}",
        "de": "❓ {question}",
        "en": "❓ {question}",
    },
    "skip_button": {"ru": "Пропустить", "uk": "Пропустити", "de": "Überspringen", "en": "Skip"},
    "answer_saved": {
        "ru": "Сохранил ✅",
        "uk": "Зберіг ✅",
        "de": "Gespeichert ✅",
        "en": "Saved ✅",
    },
    "skipped": {"ru": "Пропущено.", "uk": "Пропущено.", "de": "Übersprungen.", "en": "Skipped."},
    "all_answered": {
        "ru": "Вопросов больше нет 🎉 Профиль можно посмотреть на сайте.",
        "uk": "Питань більше немає 🎉 Профіль можна переглянути на сайті.",
        "de": "Keine offenen Fragen mehr 🎉 Dein Profil findest du auf der Website.",
        "en": "No more questions 🎉 Your profile is on the website.",
    },
    "no_questions": {
        "ru": "Открытых вопросов нет. Когда появятся вакансии, они придут сюда.",
        "uk": "Відкритих питань немає. Коли з'являться вакансії, вони прийдуть сюди.",
        "de": "Keine offenen Fragen. Passende Stellen kommen hierher, sobald es sie gibt.",
        "en": "No open questions. Matching jobs will arrive here once there are any.",
    },
    "no_profile": {
        "ru": "Профиля ещё нет. Загрузи Lebenslauf на сайте, и я задам пару вопросов.",
        "uk": "Профілю ще немає. Завантаж Lebenslauf на сайті, і я поставлю кілька питань.",
        "de": "Noch kein Profil. Lade deinen Lebenslauf auf der Website hoch, dann frage ich nach.",
        "en": "No profile yet. Upload your CV on the website and I'll ask a few questions.",
    },
    "not_linked": {
        "ru": "Этот чат не привязан. Открой сайт → Аккаунт → Telegram → «Создать ссылку».",
        "uk": "Цей чат не прив'язано. Відкрий сайт → Акаунт → Telegram → «Створити посилання».",
        "de": "Dieser Chat ist nicht verknüpft. Website → Konto → Telegram → „Link erstellen“.",
        "en": "This chat isn't linked. Website → Account → Telegram → “Create link”.",
    },
    "llm_rate_limited": {
        "ru": "⏸ Лимит Claude исчерпан, продолжу позже (примерно в {until}). Вакансии копятся в очереди.",
        "uk": "⏸ Ліміт Claude вичерпано, продовжу пізніше (приблизно о {until}). Вакансії накопичуються в черзі.",
        "de": "⏸ Claude-Limit erreicht, ich mache später weiter (ca. {until}). Stellen werden in der Warteschlange gesammelt.",
        "en": "⏸ Claude limit reached, I'll continue later (around {until}). Vacancies are queued.",
    },
    "llm_auth_error": {
        "ru": "⚠️ Claude Code не авторизован (истёк вход или токен). Выполни `claude /login` (на VPS — `claude setup-token`). До этого вызовы на паузе.",
        "uk": "⚠️ Claude Code не авторизований (сплив вхід або токен). Виконай `claude /login` (на VPS — `claude setup-token`). До того виклики на паузі.",
        "de": "⚠️ Claude Code ist nicht angemeldet (Login oder Token abgelaufen). Führe `claude /login` aus (auf dem VPS `claude setup-token`). Bis dahin sind Aufrufe pausiert.",
        "en": "⚠️ Claude Code is not authenticated (login or token expired). Run `claude /login` (on the VPS: `claude setup-token`). Calls are paused until then.",
    },
    "linked": {
        "ru": "✅ Аккаунт привязан. Сюда будут приходить вакансии и уведомления.",
        "uk": "✅ Акаунт прив'язано. Сюди надходитимуть вакансії та сповіщення.",
        "de": "✅ Konto verknüpft. Stellenangebote und Benachrichtigungen kommen hierher.",
        "en": "✅ Account linked. Vacancies and notifications will arrive here.",
    },
    "link_invalid": {
        "ru": "Ссылка недействительна или устарела. Создай новую в настройках аккаунта на сайте.",
        "uk": "Посилання недійсне або застаріле. Створи нове в налаштуваннях акаунта на сайті.",
        "de": "Der Link ist ungültig oder abgelaufen. Erstelle einen neuen in den Kontoeinstellungen.",
        "en": "This link is invalid or expired. Create a new one in your account settings.",
    },
    "chat_taken": {
        "ru": "Этот Telegram уже привязан к другому аккаунту.",
        "uk": "Цей Telegram вже прив'язаний до іншого акаунта.",
        "de": "Dieses Telegram ist bereits mit einem anderen Konto verknüpft.",
        "en": "This Telegram is already linked to another account.",
    },
    "start_no_token": {
        "ru": "Привет! Чтобы привязать бота, открой сайт → Аккаунт → «Привязать Telegram».",
        "uk": "Привіт! Щоб прив'язати бота, відкрий сайт → Акаунт → «Прив'язати Telegram».",
        "de": "Hallo! Zum Verknüpfen öffne die Website → Konto → „Telegram verknüpfen“.",
        "en": "Hi! To link this bot, open the website → Account → “Link Telegram”.",
    },
    "todo_title": {
        "ru": "📌 На сегодня",
        "uk": "📌 На сьогодні",
        "de": "📌 Heute dran",
        "en": "📌 For today",
    },
    "todo_none": {
        "ru": "На сегодня дел по откликам нет. Хороший момент отправить новый 🙂",
        "uk": "На сьогодні справ із відгуками немає. Гарний момент надіслати новий 🙂",
        "de": "Heute ist nichts offen. Ein guter Moment für eine neue Bewerbung 🙂",
        "en": "Nothing due today. A good moment to send a new application 🙂",
    },
    "todo_more": {
        "ru": "…и ещё {count}. Весь список на сайте.",
        "uk": "…і ще {count}. Увесь список на сайті.",
        "de": "…und {count} weitere. Die ganze Liste ist auf der Website.",
        "en": "…and {count} more. The full list is on the website.",
    },
    "todo_decide": {
        "ru": "решить по офферу",
        "uk": "вирішити щодо оферу",
        "de": "über das Angebot entscheiden",
        "en": "decide on the offer",
    },
    "todo_prepare": {
        "ru": "подготовиться к разговору",
        "uk": "підготуватися до розмови",
        "de": "aufs Gespräch vorbereiten",
        "en": "prepare for the interview",
    },
    "todo_answer": {
        "ru": "ответить на сообщение",
        "uk": "відповісти на повідомлення",
        "de": "auf die Nachricht antworten",
        "en": "answer their message",
    },
    "todo_step": {
        "ru": "запланированный шаг",
        "uk": "запланований крок",
        "de": "geplanter Schritt",
        "en": "planned step",
    },
    "todo_follow_up": {
        "ru": "напомнить о себе, тишина {days} дн.",
        "uk": "нагадати про себе, тиша {days} дн.",
        "de": "nachhaken, seit {days} Tagen keine Antwort",
        "en": "follow up, {days} days of silence",
    },
    "todo_stale": {
        "ru": "тишина {days} дн., можно закрывать",
        "uk": "тиша {days} дн., можна закривати",
        "de": "seit {days} Tagen still, kann geschlossen werden",
        "en": "{days} days of silence, you can close it",
    },
    "add_usage": {
        "ru": "Напиши так:\n/add Компания; Должность; Зарплата\nЗарплата необязательна. Для фриланса: /bid Клиент; Заказ; Ставка",
        "uk": "Напиши так:\n/add Компанія; Посада; Зарплата\nЗарплата необов'язкова. Для фрилансу: /bid Клієнт; Замовлення; Ставка",
        "de": "Schreib so:\n/add Firma; Stelle; Gehalt\nGehalt ist optional. Für Freelance: /bid Kunde; Projekt; Satz",
        "en": "Write it like this:\n/add Company; Position; Pay\nPay is optional. For freelance: /bid Client; Project; Rate",
    },
    "add_done": {
        "ru": "Записал отклик ✅",
        "uk": "Записав відгук ✅",
        "de": "Bewerbung notiert ✅",
        "en": "Application saved ✅",
    },
    "add_duplicate": {
        "ru": "⚠️ В эту компанию ты уже откликался, раз: {count}.",
        "uk": "⚠️ До цієї компанії ти вже відгукувався, разів: {count}.",
        "de": "⚠️ Bei dieser Firma hast du dich schon beworben ({count}×).",
        "en": "⚠️ You already applied to this company ({count}×).",
    },
    "apps_none": {
        "ru": "Активных откликов нет. Добавить: /add Компания; Должность",
        "uk": "Активних відгуків немає. Додати: /add Компанія; Посада",
        "de": "Keine offenen Bewerbungen. Hinzufügen: /add Firma; Stelle",
        "en": "No active applications. Add one: /add Company; Position",
    },
    "apps_more": {
        "ru": "Показал последние {shown} из {total}. Остальные на сайте.",
        "uk": "Показав останні {shown} з {total}. Решта на сайті.",
        "de": "Die letzten {shown} von {total}. Der Rest ist auf der Website.",
        "en": "Showing the latest {shown} of {total}. The rest are on the website.",
    },
    "app_undo": {"ru": "↩ Отменить", "uk": "↩ Скасувати", "de": "↩ Rückgängig", "en": "↩ Undo"},
    "app_changed": {
        "ru": "Статус: {status}",
        "uk": "Статус: {status}",
        "de": "Status: {status}",
        "en": "Status: {status}",
    },
    "app_gone": {
        "ru": "Этого отклика больше нет.",
        "uk": "Цього відгуку більше немає.",
        "de": "Diese Bewerbung gibt es nicht mehr.",
        "en": "This application no longer exists.",
    },
    "vac_not_set_up": {
        "ru": "Сначала настрой поиск на сайте, вкладка «Вакансии».",
        "uk": "Спочатку налаштуй пошук на сайті, вкладка «Вакансії».",
        "de": "Richte zuerst die Suche auf der Website ein, Tab „Stellen“.",
        "en": "Set up the search on the website first, tab “Vacancies”.",
    },
    "vac_none": {
        "ru": "Новых подходящих вакансий пока нет.",
        "uk": "Нових відповідних вакансій поки немає.",
        "de": "Gerade keine neuen passenden Stellen.",
        "en": "No new matching vacancies right now.",
    },
    "vac_more": {
        "ru": "Показал лучшие {shown} из {total}. Остальные на сайте.",
        "uk": "Показав найкращі {shown} з {total}. Решта на сайті.",
        "de": "Die besten {shown} von {total}. Der Rest ist auf der Website.",
        "en": "The best {shown} of {total}. The rest are on the website.",
    },
    "vac_fresh": {
        "ru": "🔎 Новых подходящих вакансий: {count}. Лучшие: /jobs",
        "uk": "🔎 Нових відповідних вакансій: {count}. Найкращі: /jobs",
        "de": "🔎 Neue passende Stellen: {count}. Die besten: /jobs",
        "en": "🔎 New matching vacancies: {count}. The best: /jobs",
    },
    "vac_fit": {
        "ru": "Совпадение: {pct}%",
        "uk": "Збіг: {pct}%",
        "de": "Passung: {pct}%",
        "en": "Fit: {pct}%",
    },
    "vac_skills": {
        "ru": "Совпали слова: {skills}",
        "uk": "Збіглися слова: {skills}",
        "de": "Gleiche Begriffe: {skills}",
        "en": "Matching words: {skills}",
    },
    "vac_applied": {
        "ru": "✅ Откликнулся",
        "uk": "✅ Відгукнувся",
        "de": "✅ Beworben",
        "en": "✅ Applied",
    },
    "vac_save": {
        "ru": "📌 Сохранить",
        "uk": "📌 Зберегти",
        "de": "📌 Merken",
        "en": "📌 Save",
    },
    "vac_skip": {
        "ru": "Пропустить",
        "uk": "Пропустити",
        "de": "Überspringen",
        "en": "Skip",
    },
    "vac_restore": {
        "ru": "↩ Вернуть",
        "uk": "↩ Повернути",
        "de": "↩ Zurückholen",
        "en": "↩ Restore",
    },
    "vac_done_applied": {
        "ru": "Записал в отклики ✅",
        "uk": "Записав у відгуки ✅",
        "de": "Als Bewerbung notiert ✅",
        "en": "Added to your applications ✅",
    },
    "vac_done_saved": {
        "ru": "Сохранил в откликах 📌",
        "uk": "Зберіг у відгуках 📌",
        "de": "In den Bewerbungen gemerkt 📌",
        "en": "Saved in your applications 📌",
    },
    "vac_done_skip": {
        "ru": "Пропущено",
        "uk": "Пропущено",
        "de": "Übersprungen",
        "en": "Skipped",
    },
    "vac_done_restore": {
        "ru": "Вернул в список",
        "uk": "Повернув до списку",
        "de": "Wieder in der Liste",
        "en": "Back in the list",
    },
    "vac_gone": {
        "ru": "Этой вакансии уже нет в списке.",
        "uk": "Цієї вакансії вже немає у списку.",
        "de": "Diese Stelle ist nicht mehr in der Liste.",
        "en": "This vacancy is no longer in the list.",
    },
}


def t(key: str, locale: str | None, **params: object) -> str:
    variants = TEXTS[key]
    lang = (locale or "en").split("-")[0]
    text = variants.get(lang, variants["en"])
    return text.format(**params) if params else text
