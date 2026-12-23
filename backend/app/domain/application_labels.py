"""Localized names used outside the website: Excel export and the bot."""

from app.db.models import ApplicationKind

Labels = dict[str, tuple[str, str, str, str]]
LOCALES = ("de", "en", "ru", "uk")

# key: (de, en, ru, uk)
LABELS: Labels = {
    "kind.job": ("Jobs", "Jobs", "Работа", "Робота"),
    "kind.freelance": ("Freelance", "Freelance", "Фриланс", "Фриланс"),
    "status.saved": ("Gemerkt", "Saved", "Сохранено", "Збережено"),
    "status.applied": ("Beworben", "Applied", "Откликнулся", "Відгукнувся"),
    "status.viewed": ("Angesehen", "Viewed", "Просмотрено", "Переглянуто"),
    "status.replied": ("Antwort", "Replied", "Ответили", "Відповіли"),
    "status.interview": ("Gespräch", "Interview", "Собеседование", "Співбесіда"),
    "status.offer": ("Angebot", "Offer", "Оффер", "Офер"),
    "status.accepted": ("Zugesagt", "Accepted", "Принял", "Прийняв"),
    "status.rejected": ("Absage", "Rejected", "Отказ", "Відмова"),
    "status.withdrawn": ("Zurückgezogen", "Withdrawn", "Отозвал", "Відкликав"),
    "freelance.applied": ("Angebot gesendet", "Proposal sent", "Заявка", "Заявка"),
    "freelance.interview": ("Call", "Call", "Созвон", "Дзвінок"),
    "freelance.accepted": ("Vertrag", "Contract", "Контракт", "Контракт"),
    "job_type.full_time": ("Vollzeit", "Full-time", "Полный день", "Повний день"),
    "job_type.part_time": ("Teilzeit", "Part-time", "Частичная занятость", "Часткова зайнятість"),
    "job_type.student": ("Werkstudent", "Working student", "Werkstudent", "Werkstudent"),
    "job_type.minijob": ("Mini-/Midijob", "Mini/midi job", "Mini-/Midijob", "Mini-/Midijob"),
    "job_type.internship": ("Praktikum", "Internship", "Стажировка", "Стажування"),
    "job_type.freelance": ("Freie Mitarbeit", "Contractor", "Контракт", "Контракт"),
    "pay_period.hour": ("pro Stunde", "per hour", "в час", "за годину"),
    "pay_period.month": ("pro Monat", "per month", "в месяц", "на місяць"),
    "pay_period.year": ("pro Jahr", "per year", "в год", "на рік"),
    "pay_period.project": ("pro Projekt", "per project", "за проект", "за проєкт"),
    "column.company": ("Firma", "Company", "Компания", "Компанія"),
    "column.title": ("Stelle", "Position", "Должность", "Посада"),
    "column.location": ("Ort", "Location", "Место", "Місце"),
    "column.status": ("Status", "Status", "Статус", "Статус"),
    "column.applied_on": ("Beworben am", "Applied on", "Дата отклика", "Дата відгуку"),
    "column.pay_min": ("Gehalt von", "Pay from", "Зарплата от", "Зарплата від"),
    "column.pay_max": ("Gehalt bis", "Pay to", "Зарплата до", "Зарплата до"),
    "column.currency": ("Währung", "Currency", "Валюта", "Валюта"),
    "column.pay_period": ("Zeitraum", "Period", "Период", "Період"),
    "column.fit_pct": ("Übereinstimmung", "Fit", "Совпадение", "Збіг"),
    "column.source": ("Quelle", "Source", "Источник", "Джерело"),
    "column.job_type": ("Art", "Type", "Тип", "Тип"),
    "column.cv_version": ("CV-Version", "CV version", "Версия резюме", "Версія резюме"),
    "column.next_step": ("Nächster Schritt", "Next step", "Следующий шаг", "Наступний крок"),
    "column.next_step_on": ("Fällig am", "Due on", "Срок", "Термін"),
    "column.contact": ("Kontakt", "Contact", "Контакт", "Контакт"),
    "column.url": ("Link", "Link", "Ссылка", "Посилання"),
    "column.notes": ("Notizen", "Notes", "Заметки", "Нотатки"),
    "column.connects": ("Connects", "Connects", "Connects", "Connects"),
    "column.competitors": ("Mitbewerber", "Competitors", "Конкуренты", "Конкуренти"),
    "column.client_rating": ("Kundenbewertung", "Client rating", "Рейтинг клиента", "Рейтинг клієнта"),
    "column.earned": ("Verdient", "Earned", "Заработано", "Зароблено"),
    "stats.title": ("Statistik", "Statistics", "Статистика", "Статистика"),
    "stats.rejected": ("Absagen", "Rejections", "Отказы", "Відмови"),
    "stats.waiting": ("Noch ohne Antwort", "No answer yet", "Ждут ответа", "Чекають відповіді"),
    "stats.fit": ("Ø Übereinstimmung", "Average fit", "Среднее совпадение", "Середній збіг"),
    "stats.response_days": ("Tage bis zur Antwort (Median)", "Days until an answer (median)", "Дней до ответа (медиана)", "Днів до відповіді (медіана)"),
    "stats.average_pay": ("Ø Gehalt", "Average pay", "Средняя зарплата", "Середня зарплата"),
}  # fmt: skip


def label(key: str, locale: str) -> str:
    index = LOCALES.index(locale) if locale in LOCALES else LOCALES.index("en")
    return LABELS[key][index]


def status_label(kind: str, status: str, locale: str) -> str:
    """Freelance renames some stages: a proposal, a call, a contract."""
    own = f"freelance.{status}"
    return label(own if kind == ApplicationKind.FREELANCE and own in LABELS else f"status.{status}", locale)  # fmt: skip
