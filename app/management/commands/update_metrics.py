# -*- coding: utf-8 -*-
"""Фонове оновлення наукометричних показників.

Запускається зі сторінки «Оновлення наукометрії». Весь стан пише
в таблицю update_job, тому сторінку можна закрити - прогрес не зникне.

    python3 manage.py update_metrics --source scholar --stage quick
    python3 manage.py update_metrics --source scholar --stage tail
    python3 manage.py update_metrics --source scopus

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
"""
import random
import time

import requests
from bs4 import BeautifulSoup

from django.core.management.base import BaseCommand
from django.utils import timezone

from app.models import Scientist, UpdateJob, UpdateJobError


SCHOLAR_HOST = 'https://scholar.google.com'
PAGE_SIZE = 100

# Темп підібраний так, щоб із сервера йшло близько 15 звернень на годину.
# Це свідомо повільно: один IP університету, який читає сотні профілів,
# для Google завжди підозрілий, і рятує тільки рідкість звернень.
QUICK_PAUSE = 240.0      # між науковцями у швидкому проході
TAIL_PAUSE = 360.0       # між науковцями у проході по великих профілях
PAGE_PAUSE = 30.0        # між сторінками одного профілю
SCOPUS_PAUSE = 0.2       # Scopus має власний ключ і темпом не переймається

# Скільки відмов поспіль терпимо, перш ніж зупинитись самі.
GIVE_UP_AFTER = 4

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
            raise ScholarBlocked()
        if not target.startswith('http'):
            target = SCHOLAR_HOST + target
        response = session.get(target, timeout=40)

    if looks_blocked(response):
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

        try:
            if source == 'wos':
                self.finish_wos(job)
            else:
                self.run_source(job, source, job.stage or stage, limit,
                                options['pause'])
        except Exception as exc:                       # noqa: BLE001
            job.status = 'failed'
            job.note = u'Запуск обірвався: %s: %s' % (type(exc).__name__, str(exc)[:300])
            job.finished = timezone.now()
            job.current_name = ''
            job.save(update_fields=['status', 'note', 'finished', 'current_name'])
            raise

    # ------------------------------------------------------------------ #

    def finish_wos(self, job):
        """Web of Science нема чим оновлювати, і це впирається не в код."""
        base = Scientist.objects.filter(draft=False)
        have_id = base.exclude(publons='').exclude(publons__isnull=True).count()
        have_h = base.filter(h_index_publons__gt=0).count()
        job.status = 'failed'
        job.total = have_id
        job.note = (u'Автоматичне оновлення Web of Science не підключене, і поки '
                    u'не може бути. Clarivate віддає показники лише за ліцензією, '
                    u'прив’язаною до передплати організації, а чинної передплати '
                    u'на Web of Science в університету немає. Безкоштовний рівень '
                    u'Starter API дає 50 запитів на добу і не повертає цитувань, '
                    u'тож h-індекс з нього не порахувати; єдиний API, де h-індекс '
                    u'заявлений прямо, - платний Researcher API, і він теж вимагає '
                    u'передплати. Зараз ідентифікатор WoS заповнений у %d науковців, '
                    u'показники є у %d з них, і заводяться вони вручну або '
                    u'імпортом з Excel.' % (have_id, have_h))
        job.finished = timezone.now()
        job.save()
        self.stdout.write(job.note)

    # ------------------------------------------------------------------ #

    def pick(self, source, stage, limit):
        """Беремо тих, кого найдовше не оновлювали - так порції самі чергуються."""
        field = 'scopusid' if source == 'scopus' else 'google_scholar'
        qs = Scientist.objects.filter(draft=False).exclude(**{field: ''}) \
                              .exclude(**{'%s__isnull' % field: True})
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
        else:
            self.session = scholar_session()
            default = QUICK_PAUSE if stage == 'quick' else TAIL_PAUSE
            base_pause = default if pause_override is None else pause_override
            give_up_after = GIVE_UP_AFTER

        streak = 0
        started = time.time()

        for i, person in enumerate(people, 1):
            if self.stop_asked or self.stop_requested(job):
                self.wrap_up(job, 'stopped',
                             u'Зупинено вручну на %d-му з %d.' % (i - 1, len(people)))
                return

            name = (u'%s %s %s' % (person.lastname_uk, person.firstname_uk,
                                   person.middlename_uk or '')).strip()
            job.current_name = name
            job.heartbeat = timezone.now()
            job.save(update_fields=['current_name', 'heartbeat'])

            try:
                if source == 'scopus':
                    h_now, pub_now = self.fetch_scopus(person)
                else:
                    h_now, pub_now = self.fetch_scholar(job, person, stage)

                field_h = ('h_index_scopus' if source == 'scopus'
                           else 'h_index_google_scholar')
                field_p = ('scopus_count_pub' if source == 'scopus'
                           else 'google_scholar_count_pub')
                if (getattr(person, field_h), getattr(person, field_p)) != (h_now, pub_now):
                    setattr(person, field_h, h_now)
                    setattr(person, field_p, pub_now)
                    job.changed += 1
                else:
                    job.unchanged += 1
                # зберігаємо навіть без змін: date_update має зрушити,
                # інакше наступна порція візьме тих самих людей
                person.save()
                streak = 0
            except Exception as exc:                   # noqa: BLE001
                from app.views import describe_update_error
                reason = describe_update_error(exc)
                UpdateJobError.objects.create(job=job, profile_id=person.profile_id,
                                              name=name, reason=reason[:1000])
                job.errors += 1
                # порожній чи закритий профіль - це не відмова Google,
                # такі не мають наближати аварійну зупинку
                if type(exc).__name__ not in ('AttributeError', 'ScholarProfileMissing'):
                    streak += 1

            job.processed = i
            job.heartbeat = timezone.now()
            job.save(update_fields=['processed', 'changed', 'unchanged',
                                    'errors', 'heartbeat'])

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
        job.finished = timezone.now()
        job.heartbeat = timezone.now()
        job.save(update_fields=['status', 'note', 'current_name',
                                'finished', 'heartbeat'])
        self.stdout.write(note)


def human_minutes(minutes):
    if minutes < 60:
        return u'%d хв' % round(minutes)
    hours, rest = divmod(int(round(minutes)), 60)
    if hours < 24:
        return u'%d год %d хв' % (hours, rest)
    days, hours = divmod(hours, 24)
    return u'%d дн %d год' % (days, hours)
