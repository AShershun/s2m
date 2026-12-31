# -*- coding: utf-8 -*-
"""Фонове оновлення наукометричних показників.

Запускається зі сторінки «Оновлення наукометрії». Весь стан пише
в таблицю update_job, тому сторінку можна закрити - прогрес не зникне.

    python3 manage.py update_metrics --source scholar --stage quick
    python3 manage.py update_metrics --source scholar --stage tail
    python3 manage.py update_metrics --source scopus
    python3 manage.py update_metrics --source wos --limit 40

Про Google Scholar. Пакетного доступу він не має: показники кожного
науковця лежать на окремій сторінці. Зате h-індекс віддається РАЗОМ
з першою сторінкою профілю - за нього не треба платити жодним зайвим
зверненням. Дорого коштує лише кількість публікацій: список статей
йде порціями по 100, і щоб їх перелічити, треба дійти до кінця.

Тому проходів два:

  quick - одне звернення на людину. Дає h-індекс усім, а заразом
          і точну кількість публікацій тим, у кого профіль уміщається
          в одну сторінку (таких близько трьох чвертей).
  tail  - лише ті, у кого понад 100 публікацій. Тут рахуємо хвіст,
          але не гортаємо від початку: питаємо одразу з тієї позиції,
          яку вже знаємо з минулого разу.

Про Web of Science. Передплати в університету немає, тож API Clarivate
недоступний. Зате сторінка профілю показує h-індекс і кількість публікацій
безкоштовно всім - там і беремо. Складність у тому, що сторінка намальована
на Angular: звичайний запит віддає порожню оболонку, цифри з'являються лише
після виконання JavaScript. Тому сторінку відкриває справжній браузер
у сусідньому контейнері s2m_render, а сюди повертається готова розмітка.
Одна людина - одне відкриття сторінки.
"""
import random
import datetime
import re
import time

import requests
from bs4 import BeautifulSoup

from django.core.management.base import BaseCommand
from django.utils import timezone

from app.models import (Scientist, UpdateJob, UpdateJobError,
                        ScientistIssue, note_issue, clear_issue)


SCHOLAR_HOST = 'https://scholar.google.com'
PAGE_SIZE = 100

# Темп підібраний так, щоб із сервера йшло близько 15 звернень на годину.
# Це свідомо повільно: один IP університету, який читає сотні профілів,
# для Google завжди підозрілий, і рятує тільки рідкість звернень.
QUICK_PAUSE = 240.0      # між науковцями у швидкому проході
TAIL_PAUSE = 360.0       # між науковцями у проході по великих профілях
PAGE_PAUSE = 30.0        # між сторінками одного профілю
SCOPUS_PAUSE = 0.2       # Scopus має власний ключ і темпом не переймається

# Web of Science. Темп ще обережніший за Google Scholar: умови користування
# Clarivate автоматичний збір не вітають, а адреса в нас одна на весь
# університет. П'ять хвилин базової паузи з розкидом дають 3-8 хвилин
# між людьми, тобто близько десяти звернень на годину.
WOS_PAUSE = 300.0
WOS_HOST = 'https://www.webofscience.com'
# Служба з браузером. Вона живе в сусідньому контейнері, назовні не
# відкрита і вміє ходити лише на webofscience.com - див. render/server.py.
RENDER_URL = 'http://s2m_render:3000/render'
RENDER_TIMEOUT = 200

# Скільки відмов поспіль терпимо, перш ніж зупинитись самі.
SOURCE_NAMES = {'scholar': u'Google Scholar', 'wos': u'Web of Science',
                'scopus': u'Scopus'}


GIVE_UP_AFTER = 4

# Скільки «сторінок без показників» поспіль терпіти, перш ніж піти й
# перевірити, чи це не ми. Три - бо два підряд порожні профілі в списку
# цілком трапляються, а три вже схоже на систему.
SOFT_DOUBT = 3

# Яке поле в картці науковця відповідає кожній базі: де лежить
# ідентифікатор і куди писати результат.
SOURCE_FIELDS = {
    'scopus':  {'id': 'scopusid',       'h': 'h_index_scopus',
                'pub': 'scopus_count_pub'},
    'scholar': {'id': 'google_scholar', 'h': 'h_index_google_scholar',
                'pub': 'google_scholar_count_pub'},
    'wos':     {'id': 'publons',        'h': 'h_index_publons',
                'pub': 'publons_count_pub'},
}

USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 '
    '(KHTML, like Gecko) Version/18.1 Safari/605.1.15',
]


class ScholarBlocked(Exception):
    """Google показав капчу замість сторінки."""


class ScholarProfileMissing(Exception):
    """Сторінка відкрилась, але профілю на ній немає."""


class WosBlocked(Exception):
    """Clarivate перестав віддавати сторінки."""


class WosProfileMissing(Exception):
    """Сторінка відкрилась, але показників на ній немає."""


class RenderUnavailable(Exception):
    """Контейнер із браузером не відповідає."""


def scholar_session():
    """Одна сесія на весь запуск: кукі зберігаються, як у живого читача."""
    session = requests.Session()
    session.headers.update({
        'User-Agent': random.choice(USER_AGENTS),
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,'
                  'image/avif,image/webp,*/*;q=0.8',
        'Accept-Language': 'uk-UA,uk;q=0.9,en-US;q=0.8,en;q=0.7',
        'Accept-Encoding': 'gzip, deflate',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Sec-Fetch-Dest': 'document',
        'Sec-Fetch-Mode': 'navigate',
        'Sec-Fetch-Site': 'none',
        'Sec-Fetch-User': '?1',
    })
    return session


def profile_url(scholar_id, cstart=0):
    return '%s/citations?hl=uk&user=%s&pagesize=%d&cstart=%d' % (
        SCHOLAR_HOST, scholar_id, PAGE_SIZE, cstart)


def looks_blocked(response):
    if response.status_code in (429, 403):
        return True
    if '/sorry/' in (response.headers.get('location') or ''):
        return True
    if '/sorry/' in response.url:
        return True
    return 'gsc_captcha' in response.text or 'CaptchaRedirect' in response.text


def fetch_page(session, url):
    """Одне звернення до Google Scholar. Повертає розібрану сторінку."""
    response = session.get(url, timeout=40, allow_redirects=False)

    if response.status_code in (301, 302, 303, 307, 308):
        target = response.headers.get('location') or ''
        if '/sorry/' in target:
            mark_blocked('scholar', u'перекинуло на /sorry/')
            raise ScholarBlocked()
        if not target.startswith('http'):
            target = SCHOLAR_HOST + target
        response = session.get(target, timeout=40)

    if looks_blocked(response):
        mark_blocked('scholar', u'на сторінці капча')
        raise ScholarBlocked()
    if response.status_code != 200:
        raise ScholarProfileMissing(u'HTTP %d' % response.status_code)

    return BeautifulSoup(response.text, 'html.parser')


def read_page(soup):
    """Витягує з однієї сторінки все, що вона може дати.

    Повертає (h-індекс або None, скільки статей на сторінці, чи це кінець).
    """
    stats = soup.find_all('td', class_='gsc_rsb_std')
    hindex = None
    if len(stats) > 2:
        try:
            hindex = int(stats[2].text.strip())
        except ValueError:
            hindex = None

    rows = len(soup.find_all('tr', class_='gsc_a_tr'))

    more = soup.find('button', id='gsc_bpf_more')
    at_end = more is None or 'disabled' in more.attrs

    return hindex, rows, at_end


# Скільки тримати відмітку про капчу, перш ніж дозволити нову спробу.
# Блокування Google тривають годинами, тож перевіряти щохвилини немає сенсу:
# кожна спроба лише продовжує відлік. Година - компроміс між "не чіпати"
# і "не чекати до вечора, коли блокування вже минуло".
BLOCK_HOLD = datetime.timedelta(hours=1)


def mark_blocked(source, note=''):
    """Запам'ятовує, що база щойно показала капчу."""
    from app.models import BlockState
    BlockState.objects.update_or_create(
        source=source, defaults={'noticed': timezone.now(), 'note': note[:500]})


def clear_blocked(source):
    """Прибирає відмітку - базу знову видно."""
    from app.models import BlockState
    BlockState.objects.filter(source=source).delete()


def blocked_since(source):
    """Коли помітили капчу, якщо відмітка ще свіжа. Інакше None."""
    from app.models import BlockState
    row = BlockState.objects.filter(source=source).first()
    if row is None:
        return None
    if timezone.now() - row.noticed > BLOCK_HOLD:
        return None
    return row.noticed


def wos_url(researcher_id):
    return '%s/wos/author/record/%s' % (WOS_HOST, researcher_id)


def read_wos(html):
    """Дістає h-індекс і кількість публікацій зі сторінки профілю.

    Показники лежать парами: значення в одному вузлі, підпис - у сусідньому.
    Шукаємо саме за підписом, а не за порядком: якщо Clarivate колись
    переставить блоки місцями, розбір це переживе.
    """
    soup = BeautifulSoup(html, 'html.parser')

    low = html.lower()
    for mark in ('access denied', 'unusual traffic', 'are you a robot',
                 'request blocked', 'rate limit'):
        if mark in low:
            raise WosBlocked(mark)

    found = {}
    for block in soup.select('.wat-author-metric-inline-block'):
        value = block.select_one('.wat-author-metric')
        label = block.select_one('.wat-author-metric-descriptor')
        if value and label:
            found.setdefault(label.get_text(' ', strip=True).lower(),
                             value.get_text(strip=True))

    if not found:
        # запасний шлях: у тексті сторінки показники йдуть як
        # "13\nH-Index\n60\nPublications"
        text = soup.get_text('\n', strip=True)
        for name in ('H-Index', 'Publications'):
            hit = re.search(r'(\d[\d\s]*)\n%s\b' % re.escape(name), text)
            if hit:
                found[name.lower()] = hit.group(1)

    def number(key):
        raw = (found.get(key) or '').replace(u'\xa0', '').replace(' ', '')
        raw = raw.replace(',', '')
        return int(raw) if raw.isdigit() else None

    hindex = number('h-index')
    pubs = number('publications')

    if hindex is None and pubs is None:
        raise WosProfileMissing(u'на сторінці немає блоку показників')

    return (hindex or 0), (pubs or 0)


class Command(BaseCommand):
    help = u'Оновлює h-індекси та кількість публікацій із зовнішніх баз'

    def add_arguments(self, parser):
        parser.add_argument('--source', required=True,
                            choices=['scopus', 'scholar', 'wos'])
        parser.add_argument('--stage', default='quick',
                            choices=['quick', 'tail'],
                            help=u'для Google Scholar: quick - h-індекс усім, '
                                 u'tail - кількість публікацій великим профілям')
        parser.add_argument('--limit', type=int, default=0,
                            help=u'скільки науковців узяти за цей раз, 0 - усіх')
        parser.add_argument('--job', type=int, default=0,
                            help=u'id вже створеного запуску')
        parser.add_argument('--pause', type=float, default=None,
                            help=u'пауза між науковцями, секунд')
        parser.add_argument('--only', default='',
                            help=u'коди профілів через кому: узяти лише їх')

    # ------------------------------------------------------------------ #

    def handle(self, *args, **options):
        source = options['source']
        stage = options['stage'] if source == 'scholar' else ''
        limit = options['limit'] or 0

        if options['job']:
            job = UpdateJob.objects.get(pk=options['job'])
        else:
            job = UpdateJob.objects.create(source=source, stage=stage,
                                           batch_size=limit, started_by='cron')

        self.session = None
        self.stop_asked = False

        # Список може прийти рядком команди або лежати на самому запуску -
        # другий шлях потрібен тим, кого підняли з черги.
        raw = options.get('only') or job.only_list or ''
        self.only = [c.strip() for c in raw.split(',') if c.strip()]

        try:
            self.run_source(job, source, job.stage or stage, limit,
                            options['pause'])
        except Exception as exc:                       # noqa: BLE001
            job.status = 'failed'
            job.note = u'Запуск обірвався: %s: %s' % (type(exc).__name__, str(exc)[:300])
            job.finished = timezone.now()
            job.current_name = ''
            job.current_profile = ''
            job.save(update_fields=['status', 'note', 'finished',
                                    'current_name', 'current_profile'])
            raise

    # ------------------------------------------------------------------ #

    def pick(self, source, stage, limit):
        """Беремо тих, кого найдовше не оновлювали - так порції самі чергуються."""
        field = SOURCE_FIELDS[source]['id']
        qs = Scientist.objects.filter(draft=False).exclude(**{field: ''}) \
                              .exclude(**{'%s__isnull' % field: True})
        # Перепрогін виправлених: беремо названих поіменно і більше нікого.
        # Черговість за давністю тут зайва - список і так короткий.
        if getattr(self, 'only', None):
            qs = qs.filter(profile_id__in=self.only)
        if source == 'scholar' and stage == 'tail':
            # хвіст рахуємо лише тим, у кого профіль не вмістився в сторінку
            qs = qs.filter(google_scholar_count_pub__gte=PAGE_SIZE)
        qs = qs.order_by('date_update', 'profile_id')
        return list(qs[:limit] if limit else qs)

    def run_source(self, job, source, stage, limit, pause_override):
        people = self.pick(source, stage, limit)
        job.total = len(people)
        job.status = 'running'
        job.heartbeat = timezone.now()
        job.save(update_fields=['total', 'status', 'heartbeat'])

        if source == 'scopus':
            base_pause = SCOPUS_PAUSE if pause_override is None else pause_override
            give_up_after = 0          # Scopus не блокує за темп - гальма не треба
        elif source == 'wos':
            base_pause = WOS_PAUSE if pause_override is None else pause_override
            give_up_after = GIVE_UP_AFTER
        else:
            self.session = scholar_session()
            default = QUICK_PAUSE if stage == 'quick' else TAIL_PAUSE
            base_pause = default if pause_override is None else pause_override
            give_up_after = GIVE_UP_AFTER

        # Не стартуємо в уже відоме блокування: сторінка це перевіряє,
        # а підхоплення після блекауту - ні.
        if source == 'scholar':
            since = blocked_since('scholar')
            if since:
                self.wrap_up(job, 'blocked',
                             u'Google Scholar показував капчу %s. Запуск '
                             u'скасовано: поки відмітка свіжа, кожне звернення '
                             u'лише продовжує блокування. Спробуйте за годину.'
                             % timezone.localtime(since).strftime('%H:%M'))
                return

        streak = 0
        soft = 0             # поспіль сторінок без показників
        last_good = None     # останній профіль, який цього прогону відкрився
        started = time.time()

        for i, person in enumerate(people, 1):
            if self.stop_asked or self.stop_requested(job):
                self.wrap_up(job, 'stopped',
                             u'Зупинено вручну на %d-му з %d.' % (i - 1, len(people)))
                return

            name = (u'%s %s %s' % (person.lastname_uk, person.firstname_uk,
                                   person.middlename_uk or '')).strip()
            job.current_name = name
            job.current_profile = person.profile_id or ''
            job.heartbeat = timezone.now()
            job.save(update_fields=['current_name', 'current_profile',
                                    'heartbeat'])

            try:
                if source == 'scopus':
                    h_now, pub_now = self.fetch_scopus(person)
                elif source == 'wos':
                    h_now, pub_now = self.fetch_wos(person)
                else:
                    h_now, pub_now = self.fetch_scholar(job, person, stage)

                field_h = SOURCE_FIELDS[source]['h']
                field_p = SOURCE_FIELDS[source]['pub']
                h_was = getattr(person, field_h) or 0
                pub_was = getattr(person, field_p) or 0

                # Було число - стало нуль. Перший раз не віримо: лишаємо
                # старе значення і ставимо позначку. Другий раз (позначка
                # вже є) приймаємо - значить це не випадковість.
                doubt = (h_was > 0 and (h_now or 0) == 0
                         and pub_was > 0 and (pub_now or 0) == 0)
                first_doubt = doubt and not ScientistIssue.objects.filter(
                    profile_id=person.profile_id, source=source,
                    kind='vanished').exists()

                if first_doubt:
                    note_issue(person.profile_id, source, 'vanished',
                               u'Було h=%s, публікацій %s - база повернула нулі. '
                               u'Значення залишено, перевіримо наступного разу.'
                               % (h_was, pub_was))
                    job.unchanged += 1
                    person.save()
                    streak = 0
                else:
                    if doubt:
                        note_issue(person.profile_id, source, 'vanished',
                                   u'Нулі підтвердились удруге: було h=%s, '
                                   u'публікацій %s. Значення оновлено.'
                                   % (h_was, pub_was))
                    elif pub_was >= 6 and 0 < (pub_now or 0) * 2 < pub_was:
                        note_issue(person.profile_id, source, 'drop',
                                   u'Публікацій було %s, стало %s.'
                                   % (pub_was, pub_now))
                    else:
                        clear_issue(person.profile_id, source, 'vanished')
                        clear_issue(person.profile_id, source, 'drop')

                    if (h_was, pub_was) != (h_now, pub_now):
                        setattr(person, field_h, h_now)
                        setattr(person, field_p, pub_now)
                        job.changed += 1
                    else:
                        job.unchanged += 1
                    # зберігаємо навіть без змін: date_update має зрушити,
                    # інакше наступна порція візьме тих самих людей
                    person.save()
                    streak = 0

                # Дійшли сюди - отже база відповіла і профіль відкрився.
                soft = 0
                last_good = person
                clear_issue(person.profile_id, source, 'no_profile')
                clear_issue(person.profile_id, source, 'no_answer')
            except (ScholarBlocked, WosBlocked):
                # Капча підтвердження не потребує. Кожне наступне звернення
                # лише продовжує відлік, тож стаємо на місці.
                UpdateJobError.objects.create(
                    job=job, profile_id=person.profile_id, name=name,
                    reason=u'База показала захист від роботів.')
                job.errors += 1
                job.processed = i
                job.save(update_fields=['errors', 'processed'])
                self.wrap_up(job, 'blocked',
                             u'%s показав захист від роботів на %d-му з %d. '
                             u'Зупинено одразу, щоб не продовжувати блокування: '
                             u'кожне зайве звернення відсуває його далі. '
                             u'Спробувати можна за годину, решту догонить '
                             u'наступний запуск.'
                             % (SOURCE_NAMES.get(source, source), i, len(people)))
                return
            except Exception as exc:                   # noqa: BLE001
                from app.views import describe_update_error
                reason = describe_update_error(exc)
                UpdateJobError.objects.create(job=job, profile_id=person.profile_id,
                                              name=name, reason=reason[:1000])
                job.errors += 1
                # порожній чи закритий профіль - це не відмова бази даних,
                # такі не мають наближати аварійну зупинку
                quiet = type(exc).__name__ in ('AttributeError',
                                               'ScholarProfileMissing',
                                               'WosProfileMissing')
                if not quiet:
                    streak += 1

                # Чистий 404 однозначний: ідентифікатора немає, і це не
                # привід зупинятись. А «сторінка є, показників немає»
                # виглядає однаково і в порожнього профілю, і в заглушки.
                if (source == 'scholar'
                        and type(exc).__name__ == 'AttributeError'):
                    soft += 1
                else:
                    soft = 0
                # Позначка переживе цей запуск: хибний ідентифікатор чекає
                # людини, а тимчасова відмова зникне сама при наступному
                # вдалому проході.
                note_issue(person.profile_id, source,
                           'no_profile' if quiet else 'no_answer',
                           u' '.join(reason.split()))

            job.processed = i
            job.heartbeat = timezone.now()
            job.save(update_fields=['processed', 'changed', 'unchanged',
                                    'errors', 'heartbeat'])

            if soft >= SOFT_DOUBT:
                if self.scholar_still_open(last_good):
                    soft = 0        # справа таки в профілях, ідемо далі
                else:
                    mark_blocked('scholar',
                                 u'контрольний профіль теж без показників')
                    self.wrap_up(job, 'blocked',
                                 u'%d профілів поспіль повернулись без '
                                 u'показників, і контрольний теж. Схоже, це вже '
                                 u'не порожні профілі, а обмеження з нашого '
                                 u'боку. Зупинено на %d-му з %d; спробувати '
                                 u'можна за годину.' % (soft, i, len(people)))
                    return

            if give_up_after and streak >= give_up_after:
                self.wrap_up(job, 'blocked',
                             u'%d відмов поспіль - зупинено, щоб не наразити сервер '
                             u'на тривале блокування. Оброблено %d з %d. '
                             u'Решту можна догнати пізніше: наступний запуск візьме '
                             u'тих, кого найдовше не оновлювали.'
                             % (streak, i, len(people)))
                return

            if i < len(people):
                if self.nap(job, self.jitter(base_pause)):
                    self.wrap_up(job, 'stopped',
                                 u'Зупинено вручну на %d-му з %d.' % (i, len(people)))
                    return

        spent = (time.time() - started) / 60.0
        self.wrap_up(job, 'done',
                     u'Оброблено %d за %s.' % (len(people), human_minutes(spent)))

    # ------------------------------------------------------------------ #

    def jitter(self, base):
        """Рівні проміжки самі по собі виглядають як робот - тому розкид."""
        if base <= 1:
            return base
        return base * random.uniform(0.6, 1.6)

    def scholar_still_open(self, control):
        """Одне звернення до профілю, який цього прогону вже відкривався.

        Якщо й він повернувся без показників - річ не в людях, а в нас.
        Один витрачений запит дешевший, ніж решта списку, пройдена по
        блокуванню. Збій мережі блокуванням не вважаємо: мовчазна база і
        закритий кран - різні речі, і плутати їх не варто.
        """
        if control is None:
            control = (Scientist.objects.filter(draft=False)
                       .exclude(google_scholar='')
                       .exclude(google_scholar__isnull=True)
                       .filter(h_index_google_scholar__gt=0).first())
        if control is None:
            return True
        try:
            hindex, rows, _ = read_page(fetch_page(
                self.session, profile_url(u'%s' % control.google_scholar)))
        except ScholarBlocked:
            return False
        except Exception:                              # noqa: BLE001
            return True
        return hindex is not None or rows > 0

    def nap(self, job, seconds):
        """Пауза, під час якої процес подає ознаку життя і чує «Зупинити».

        Без цього довга пауза виглядала б як зависання: сторінка показувала б
        мертвий запуск, а resume_updates запустив би дубль.
        """
        deadline = time.time() + seconds
        while True:
            left = deadline - time.time()
            if left <= 0:
                return False
            time.sleep(min(15.0, left))
            # update() замість save(): пише рівно одне поле і не затирає
            # stop_requested, який саме зараз міг поставити сайт
            UpdateJob.objects.filter(pk=job.pk).update(heartbeat=timezone.now())
            if self.stop_requested(job):
                self.stop_asked = True
                return True

    def stop_requested(self, job):
        return UpdateJob.objects.filter(pk=job.pk, stop_requested=True).exists()

    # ------------------------------------------------------------------ #

    def fetch_scopus(self, person):
        from pybliometrics.scopus import AuthorRetrieval
        author = AuthorRetrieval(person.scopusid, refresh=True)
        return (author.h_index or 0), (author.document_count or 0)

    def fetch_wos(self, person):
        """Одне відкриття сторінки профілю - h-індекс і кількість публікацій.

        Сторінку малює браузер у сусідньому контейнері: Angular без
        JavaScript показників не віддає.
        """
        url = wos_url(u'%s' % person.publons)
        try:
            response = requests.get(RENDER_URL, params={'url': url},
                                    timeout=RENDER_TIMEOUT)
        except requests.RequestException as exc:
            raise RenderUnavailable(u'%s: %s' % (type(exc).__name__, exc))

        if response.status_code == 403:
            # служба пускає лише на webofscience.com - сюди ми потрапити
            # не мали б, це ознака зіпсованого ідентифікатора
            raise WosProfileMissing(u'адресу профілю відхилено службою')
        if response.status_code == 502:
            raise WosBlocked(u'сторінка не намалювалась')
        if response.status_code == 504:
            raise WosBlocked(u'сторінка не відповіла вчасно')
        if response.status_code != 200:
            raise RenderUnavailable(u'служба рендеру відповіла HTTP %d'
                                    % response.status_code)

        return read_wos(response.text)

    def fetch_scholar(self, job, person, stage):
        """Швидкий прохід - одне звернення; прохід по хвосту - одне-два."""
        scholar_id = u'%s' % person.google_scholar
        known = person.google_scholar_count_pub or 0

        if stage == 'tail':
            # h-індекс уже взято у швидкому проході, а те, що публікацій
            # понад сторінку, він же й підтвердив. Тому першу сторінку
            # перечитувати ні до чого: одразу питаємо з відомої позиції.
            return (person.h_index_google_scholar or 0,
                    self.count_tail(job, scholar_id, known, first=True))

        soup = fetch_page(self.session, profile_url(scholar_id))
        hindex, rows, at_end = read_page(soup)

        if hindex is None and rows == 0:
            raise ScholarProfileMissing(u'на сторінці немає показників')

        hindex = hindex or 0
        if at_end:
            return hindex, rows

        # профіль довший за сторінку - у швидкому проході хвіст не рахуємо,
        # але й не псуємо наявне число: ставимо щонайменше сторінку,
        # щоб прохід tail потім узяв цю людину до себе
        return hindex, max(known, PAGE_SIZE)

    def count_tail(self, job, scholar_id, known, first=False):
        """Шукає кінець списку, не гортаючи його від початку.

        Публікації майже завжди лише додаються, тому питаємо одразу
        з позиції, яку знаємо з минулого разу: Google віддасть тільки те,
        що з'явилось далі. Профіль на тисячу робіт коштує два звернення
        замість дванадцяти.
        """
        low = PAGE_SIZE                  # стільки вже точно є
        high = None                      # де кінець - поки не знаємо
        guess = max(2 * PAGE_SIZE, known)

        for step in range(8):
            # першу пробу в проході tail робимо одразу: перед нею вже
            # була довга пауза між науковцями, додавати ще одну ні до чого
            if not (first and step == 0):
                if self.nap(job, self.jitter(PAGE_PAUSE)):
                    return max(low, known)
            _, rows, at_end = read_page(
                fetch_page(self.session, profile_url(scholar_id, guess)))

            if rows and at_end:
                return guess + rows
            if rows:
                low = guess + rows
                guess = low if high is None else (low + high) // 2
            else:
                high = guess
                guess = (low + high) // 2
            if high is not None and high <= low:
                return low

        return low

    # ------------------------------------------------------------------ #

    def wrap_up(self, job, status, note):
        job.status = status
        job.note = note
        job.current_name = ''
        job.current_profile = ''
        job.finished = timezone.now()
        job.heartbeat = timezone.now()
        job.save(update_fields=['status', 'note', 'current_name',
                                'current_profile', 'finished', 'heartbeat'])
        self.stdout.write(note)

        # Повне оновлення - це два проходи поспіль. Другий запускаємо лише
        # після вдалого першого: якщо швидкий прохід уперся в блокування
        # або його зупинили, тягти слідом ще один немає сенсу.
        if status == 'done' and job.follow_up:
            self.hand_over(job)
            return

        # Черга рушає тільки після вдалого проходу. Після блокування - ні:
        # наступний упреться в ту саму капчу. Після ручної зупинки теж ні:
        # людина спиняла навмисно, і підсовувати їй новий прохід нечемно.
        # Усе, що лишилось у черзі, підбере resume_updates.
        if status == 'done':
            self.start_queued(job.source)

    def start_queued(self, source):
        """Бере з черги найстаріший запуск по цій базі й пускає його."""
        import os
        import subprocess
        import sys

        from django.conf import settings

        nxt = UpdateJob.objects.filter(source=source, status='queued') \
                               .order_by('started').first()
        if nxt is None:
            return
        nxt.status = 'running'
        nxt.started = timezone.now()
        nxt.heartbeat = timezone.now()
        nxt.save(update_fields=['status', 'started', 'heartbeat'])

        base = str(settings.BASE_DIR)
        command = [sys.executable, os.path.join(base, 'manage.py'),
                   'update_metrics', '--source', source, '--job', str(nxt.pk)]
        if nxt.stage:
            command += ['--stage', nxt.stage]
        log = open(os.path.join(base, 'update_jobs.log'), 'ab')
        subprocess.Popen(command, cwd=base, stdout=log,
                         stderr=subprocess.STDOUT,
                         start_new_session=True, close_fds=True)
        self.stdout.write(u'з черги запущено #%d' % nxt.pk)

    def hand_over(self, job):
        """Запускає прохід, який просили зробити після цього."""
        import os
        import subprocess
        import sys

        from django.conf import settings

        base = str(settings.BASE_DIR)
        nxt = UpdateJob.objects.create(
            source=job.source, stage=job.follow_up, batch_size=job.batch_size,
            started_by=job.started_by, resumed_from=job,
            note=u'Другий прохід повного оновлення.')
        command = [sys.executable, os.path.join(base, 'manage.py'),
                   'update_metrics', '--source', job.source,
                   '--limit', str(job.batch_size), '--job', str(nxt.pk),
                   '--stage', job.follow_up]
        log = open(os.path.join(base, 'update_jobs.log'), 'ab')
        subprocess.Popen(command, cwd=base, stdout=log,
                         stderr=subprocess.STDOUT,
                         start_new_session=True, close_fds=True)
        self.stdout.write(u'другий прохід запущено як #%d' % nxt.pk)


def human_minutes(minutes):
    if minutes < 60:
        return u'%d хв' % round(minutes)
    hours, rest = divmod(int(round(minutes)), 60)
    if hours < 24:
        return u'%d год %d хв' % (hours, rest)
    days, hours = divmod(hours, 24)
    return u'%d дн %d год' % (days, hours)
