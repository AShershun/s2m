import pandas as pd
import openpyxl

import os
import subprocess
import sys

from datetime import datetime, timedelta
from .forms import *
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import ListView
from django.views.generic.base import View
from django.db.models.functions import Concat
from django.db.models import F, Value
from .models import (Scientist, UpdateJob, UpdateJobError,
                     ScientistIssue, note_issue)
from openpyxl.styles import Alignment, Font, Border
from pybliometrics.scopus import *



class MainPage(View):
    """Отримання даних вчених для побудови графіку"""

    def get(self, request):
        google_scholar_h = list(Scientist.objects.all().order_by('-h_index_google_scholar', 'lastname_uk').filter(h_index_google_scholar__isnull=False, draft=False)[:10])
        scopus_h = list(Scientist.objects.all().order_by('-h_index_scopus', 'lastname_uk').filter(h_index_scopus__isnull=False, draft=False)[:10])
        publons_h = list(Scientist.objects.all().order_by('-h_index_publons', 'lastname_uk').filter(h_index_publons__isnull=False, draft=False)[:10])
        publons = list(Scientist.objects.all().order_by('-publons_count_pub', 'lastname_uk').filter(publons_count_pub__isnull=False, draft=False)[:10])
        scopus = list(Scientist.objects.all().order_by('-scopus_count_pub', 'lastname_uk').filter(scopus_count_pub__isnull=False, draft=False)[:10])

        # Publons Data
        scientist_publons = []
        publons_count_pub = []
        publons_profile_id = []

        for i in range(10):
            publons_name = (publons[i].lastname_uk + " " + publons[i].firstname_uk + " " + publons[i].middlename_uk)
            scientist_publons.append(publons_name)
            publons_pub = publons[i].publons_count_pub
            publons_count_pub.append(publons_pub)
            publons_id = publons[i].profile_id
            publons_profile_id.append(publons_id)

        # Scopus Data
        scientist_scopus = []
        scopus_count_pub = []
        scopus_profile_id = []

        for i in range(10):
            scopus_name = (scopus[i].lastname_uk + " " + scopus[i].firstname_uk + " " + scopus[i].middlename_uk)
            scientist_scopus.append(scopus_name)
            scopus_pub = scopus[i].scopus_count_pub
            scopus_count_pub.append(scopus_pub)
            scopus_id = scopus[i].profile_id
            scopus_profile_id.append(scopus_id)

        # Функція для будови context
        def generate_key(prefix, index):
            return f"{prefix}_{index + 1}"

        context = {}

        # Publons and Scopus Publications Top
        for i in range(10):
            context[generate_key('scientist_publons', i)] = scientist_publons[i]
            context[generate_key('scientist_scopus', i)] = scientist_scopus[i]
            context[generate_key('publons_count_pub', i)] = publons_count_pub[i]
            context[generate_key('scopus_count_pub', i)] = scopus_count_pub[i]
            context[generate_key('publons_profile_id', i)] = publons_profile_id[i]
            context[generate_key('scopus_profile_id', i)] = scopus_profile_id[i]

            # Scopus and Publons h index
            context[generate_key('scientist_scopus_h', i)] = f"{scopus_h[i].lastname_uk} {scopus_h[i].firstname_uk} {scopus_h[i].middlename_uk}"
            context[generate_key('scientist_publons_h', i)] = f"{publons_h[i].lastname_uk} {publons_h[i].firstname_uk} {publons_h[i].middlename_uk}"
            context[generate_key('scopus_h', i)] = scopus_h[i].h_index_scopus
            context[generate_key('publons_h', i)] = publons_h[i].h_index_publons
            context[generate_key('scopus_profile_id_h', i)] = scopus_h[i].profile_id
            context[generate_key('publons_profile_id_h', i)] = publons_h[i].profile_id

            # Google Scholar h index
            context[generate_key('scientist_google_scholar_h', i)] = f"{google_scholar_h[i].lastname_uk} {google_scholar_h[i].firstname_uk} {google_scholar_h[i].middlename_uk}"
            context[generate_key('google_scholar_h', i)] = google_scholar_h[i].h_index_google_scholar
            context[generate_key('google_scholar_profile_id_h', i)] = google_scholar_h[i].profile_id

        return render(request, "mainPage.html", context)


def mark_issues(request, people):
    """Проставляє кожному науковцеві, по яких базах у нього відкриті
    позначки: {'scholar': 'чому саме', ...}.

    Один запит на сторінку, не на картку. Для гостя взагалі не ходимо в
    базу: знаки він не побачить, а сторінка пошуку відкрита всім.
    Порожній словник ставимо завжди - щоб шаблону не довелось гадати,
    чи є взагалі таке поле.
    """
    people = list(people)
    for person in people:
        person.issue_marks = {}
    if not people or not request.user.has_perm('app.change_scientist'):
        return people
    rows = ScientistIssue.objects.filter(
        profile_id__in=[p.profile_id for p in people], state='open')
    found = {}
    for issue in rows:
        text = issue.get_kind_display()
        if issue.detail:
            text = u'%s. %s' % (text, issue.detail)
        found.setdefault(issue.profile_id, {})[issue.source] = text
    for person in people:
        person.issue_marks = found.get(person.profile_id, {})
    return people


class ScientistsPage(ListView):
    """Перелік вчених"""

    model = Scientist
    # Інститут, факультет, кафедру і спеціальності картка показує завжди,
    # тож тягнемо їх разом зі списком, а не по запиту на картку.
    queryset = (Scientist.objects.order_by('lastname_uk').filter(draft=False)
                .select_related('department__faculty__institute',
                                'post', 'degree', 'rank')
                .prefetch_related('speciality'))
    context_object_name = "scientist_list"
    template_name = "scientistsPage.html"
    paginate_by = 20

    def get_context_data(self, *args, **kwargs):
        context = super().get_context_data(*args, **kwargs)
        context['scientists_counter'] = self.queryset.count()
        context['form'] = SelectForm(initial={
            'select': self.request.GET.get('select', ''),
        })
        mark_issues(self.request, context['scientist_list'])

        return context


class Search(ListView):
    """Пошук вчених та сортування за ознаками"""

    context_object_name = "scientist_list"
    paginate_by = 25
    template_name = "scientistsPage.html"

    def get_queryset(self):
        # Те саме, що й у переліку: картка все одно покаже кафедру,
        # факультет, інститут і спеціальності.
        queryset = (Scientist.objects.filter(draft=False)
                    .select_related('department__faculty__institute',
                                    'post', 'degree', 'rank')
                    .prefetch_related('speciality'))
        q = self.request.GET.get("q") or ""
        select = self.request.GET.get('select') or 'fullname'
        filter_dropdown_menu = self.request.GET.get('filter')

        filter_mapping = {
            'fullname_up': 'lastname_uk',
            'fullname_down': '-lastname_uk',
            'gsh_up': 'h_index_google_scholar',
            'gsh_down': '-h_index_google_scholar',
            'ph_up': 'h_index_publons',
            'ph_down': '-h_index_publons',
            'sh_up': 'h_index_scopus',
            'sh_down': '-h_index_scopus',
        }

        # Поле, за яким шукаємо, для кожного пункту випадаючого списку.
        # Доти тут оброблялися лише ПІБ і кафедра, а спеціальність та ключове
        # слово мовчки потрапляли у гілку кафедри й не знаходили нічого.
        search_mapping = {
            'department': 'department__title_department__icontains',
            'speciality': 'speciality__speciality_title__icontains',
            'keyword': 'speciality__keyword__keyword_title__icontains',
        }
        sort_field = filter_mapping.get(filter_dropdown_menu, 'lastname_uk')

        if 'fullname' in select:
            queryset = queryset.annotate(
                fullname_uk=Concat(F('lastname_uk'), Value(' '), F('firstname_uk'), Value(' '), F('middlename_uk'))
            ).filter(fullname_uk__icontains=q)
        else:
            lookup = search_mapping.get(select, search_mapping['department'])
            # зв'язки «багато до багатьох» дублюють науковця на кожен збіг,
            # тому distinct() - інакше одна людина трапиться в списку кілька разів
            queryset = queryset.filter(**{lookup: q}).distinct()

        return queryset.order_by(sort_field)

    def get_context_data(self, *args, **kwargs):
        context = super().get_context_data(*args, **kwargs)
        context['scientists_counter'] = self.get_queryset().count()
        context['form'] = SelectForm(initial={
            'select': self.request.GET.get('select', ''),
        })
        mark_issues(self.request, context['scientist_list'])
        return context


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SOURCE_TITLES = {
    'scopus': u'Scopus',
    'scholar': u'Google Scholar',
    'wos': u'Web of Science',
}
SOURCE_CSS = {
    'scopus': 'src_scopus',
    'scholar': 'src_gs',
    'wos': 'src_wos',
}


def reap_lost_jobs():
    """Прибирає запуски, що лишились 'running' після перезапуску контейнера.

    Процес пише ознаку життя після кожного науковця. Якщо її немає понад
    три хвилини, живого процесу вже точно немає.
    """
    UpdateJob.objects.filter(status='running',
                             heartbeat__lt=timezone.now() - timedelta(minutes=3)).update(
        status='lost',
        finished=timezone.now(),
        current_name='',
        note=u'Запуск перервано: процес зник. Найімовірніше, перезапустили контейнер. '
             u'Усе, що встигло оновитись, у базі лишилось.')


def human_span(seconds):
    """«2 дн 4 год», «40 хв» - коротко і без зайвої точності."""
    if seconds is None:
        return ''
    minutes = int(round(seconds / 60.0))
    if minutes < 1:
        return u'менш як хвилина'
    if minutes < 60:
        return u'%d хв' % minutes
    hours, rest = divmod(minutes, 60)
    if hours < 24:
        return u'%d год %d хв' % (hours, rest) if rest else u'%d год' % hours
    days, hours = divmod(hours, 24)
    return u'%d дн %d год' % (days, hours) if hours else u'%d дн' % days


def current_profile_of(job):
    """Код профілю того, кого обробляють зараз.

    Зазвичай його пише сам збирач. Але запуск, що стартував до появи
    цього поля, його не заповнює - тоді шукаємо за прізвищем і лише
    якщо збіг один: вести на чужу сторінку гірше, ніж не вести нікуди.
    """
    if job.current_profile:
        return job.current_profile
    if not job.current_name:
        return ''
    found = list(Scientist.objects.filter(
        draft=False,
        lastname_uk=job.current_name.split()[0]
    ).values_list('profile_id', flat=True)[:2])
    return found[0] if len(found) == 1 else ''


def job_to_dict(job):
    if job is None:
        return None
    eta = job.eta
    return {
        'id': job.pk,
        'source': job.source,
        'stage': job.stage,
        'stage_text': job.get_stage_display() or '',
        'left': human_span(job.seconds_left),
        'eta': timezone.localtime(eta).strftime('%d.%m.%Y %H:%M') if eta else '',
        'status': job.status,
        'status_text': job.get_status_display(),
        'alive': job.is_alive,
        'total': job.total,
        'processed': job.processed,
        'changed': job.changed,
        'unchanged': job.unchanged,
        'errors': job.errors,
        'percent': job.percent,
        'current': job.current_name,
        'current_profile': current_profile_of(job),
        'note': job.note,
        'started_by': job.started_by,
        'started': timezone.localtime(job.started).strftime('%d.%m.%Y %H:%M'),
        'finished': (timezone.localtime(job.finished).strftime('%d.%m.%Y %H:%M')
                     if job.finished else ''),
        'resumed_from': job.resumed_from_id or 0,
        'errors_list': [{'profile_id': e.profile_id, 'name': e.name, 'reason': e.reason}
                        for e in job.error_list.all()[:60]],
    }


def source_panels():
    """Скільки науковців узагалі має ідентифікатор кожної бази і коли їх чіпали."""
    from app.management.commands.update_metrics import (
        PAGE_SIZE, QUICK_PAUSE, TAIL_PAUSE, WOS_PAUSE)

    base = Scientist.objects.filter(draft=False)
    fields = {'scopus': 'scopusid', 'scholar': 'google_scholar', 'wos': 'publons'}
    panels = []
    for key in ('scholar', 'scopus', 'wos'):
        qs = base.exclude(**{fields[key]: ''}).exclude(**{'%s__isnull' % fields[key]: True})
        oldest = qs.order_by('date_update').values_list('date_update', flat=True).first()
        have = qs.count()
        panel = {
            'key': key,
            'title': SOURCE_TITLES[key],
            'css': SOURCE_CSS[key],
            'have': have,
            'oldest': oldest,
            'job': UpdateJob.objects.filter(source=key).first(),
        }
        if key == 'scholar':
            # великі профілі - ті, чий список статей не вміщається
            # в одну сторінку: саме вони коштують зайвих звернень
            heavy = qs.filter(google_scholar_count_pub__gte=PAGE_SIZE).count()
            panel['heavy'] = heavy
            panel['light'] = have - heavy
            panel['quick_span'] = human_span(have * QUICK_PAUSE)
            panel['tail_span'] = human_span(heavy * TAIL_PAUSE)
            panel['full_span'] = human_span(have * QUICK_PAUSE
                                            + heavy * TAIL_PAUSE)
        if key == 'wos':
            panel['wos_span'] = human_span(have * WOS_PAUSE)
        panels.append(panel)
    return panels


# Скільки позначок показувати одразу: більше - і блок перетворюється
# на стрічку, яку ніхто не читає. Решта відкривається кнопкою.
ISSUES_SHOWN = 40


def open_issues(limit=ISSUES_SHOWN):
    """Позначки, які чекають людини, з прізвищами одним запитом."""
    rows = list(ScientistIssue.objects.filter(state='open')
                .order_by('source', '-last_seen')[:limit])
    codes = {r.profile_id for r in rows}
    people = {}
    if codes:
        people = {s.profile_id: s
                  for s in Scientist.objects.filter(profile_id__in=codes)}
    for r in rows:
        r.person = people.get(r.profile_id)
    return rows


@login_required(login_url='/accounts/login/')
def issue_resolve(request, issue_id):
    """Людина подивилась позначку: перевірено, не чіпати, або повернути.

    Приміткою можна лишити висновок - «профілю справді немає», «ID
    виправлено». Без неї через місяць ніхто не згадає, що саме з'ясували.
    """
    if request.method != 'POST':
        return redirect('update_dashboard')

    issue = ScientistIssue.objects.filter(pk=issue_id).first()
    if issue is None:
        return redirect('update_dashboard')

    state = request.POST.get('state', '')
    if state in ('open', 'checked', 'ignored'):
        issue.state = state
        issue.changed_by = request.user.get_username()
        issue.changed_at = timezone.now()
        note = request.POST.get('note', '').strip()
        if note:
            issue.note = note[:2000]
        issue.save(update_fields=['state', 'changed_by', 'changed_at', 'note'])

    back = request.POST.get('back', '')
    if back.startswith('/') and not back.startswith('//'):
        return redirect(back)
    return redirect('update_dashboard')


@login_required(login_url='/accounts/login/')
def issue_add(request):
    """Позначка, поставлена руками: щось не так, а чим - напишемо самі."""
    if request.method != 'POST':
        return redirect('update_dashboard')
    code = request.POST.get('profile_id', '').strip()
    source = request.POST.get('source', '').strip()
    note = request.POST.get('note', '').strip()
    if code and source in ('scopus', 'scholar', 'wos'):
        issue = note_issue(code, source, 'manual', note[:2000])
        if issue is not None:
            issue.note = note[:2000]
            issue.changed_by = request.user.get_username()
            issue.changed_at = timezone.now()
            issue.save(update_fields=['note', 'changed_by', 'changed_at'])
    back = request.POST.get('back', '')
    if back.startswith('/') and not back.startswith('//'):
        return redirect(back)
    return redirect('update_dashboard')


@login_required(login_url='/accounts/login/')
@require_POST
def issue_recheck(request):
    """Перепрогін тих, кого позначили як виправлених.

    Беремо позначки в стані «перевірено» і запускаємо по одному прогону
    на кожну базу, де такі є - лише з цими людьми. Вдалий прохід прибере
    позначку сам; якщо біда лишилась, note_issue поверне її в «потребує
    уваги», і ми про це дізнаємось за хвилини, а не за добу.
    """
    rows = ScientistIssue.objects.filter(state='checked')
    by_source = {}
    for issue in rows:
        by_source.setdefault(issue.source, set()).add(issue.profile_id)

    if not by_source:
        messages.info(request, u'Немає позначок у стані «Перевірено». '
                               u'Спершу виправте дані й натисніть «Перевірено» '
                               u'на тих, кого полагодили.')
        return redirect('update_dashboard')

    reap_lost_jobs()
    started, queued, skipped = [], [], []

    for source, codes in sorted(by_source.items()):
        if source not in SOURCE_TITLES:
            continue
        codes = sorted(codes)
        busy = any(j.is_alive for j in UpdateJob.objects.filter(
            source=source, status='running'))
        held = (source == 'scholar'
                and __import__('app.management.commands.update_metrics',
                               fromlist=['blocked_since'])
                .blocked_since('scholar') is not None)

        if UpdateJob.objects.filter(source=source, status='queued').exists():
            skipped.append(u'%s (уже в черзі)' % SOURCE_TITLES[source])
            continue

        job = UpdateJob.objects.create(
            source=source, stage='quick' if source == 'scholar' else '',
            batch_size=len(codes), only_list=u','.join(codes),
            status='queued' if (busy or held) else 'running',
            started_by=u'%s, перевірка виправлених' % request.user.get_username())

        if busy or held:
            # Не відмовляємо, як раніше, а ставимо в чергу: її підбере
            # або прохід, що зараз іде, щойно скінчиться вдало, або
            # resume_updates протягом чверті години.
            queued.append(u'%s - %d (%s)'
                          % (SOURCE_TITLES[source], len(codes),
                             u'показує капчу' if held else u'зараз іде прохід'))
            continue
        command = [sys.executable, os.path.join(BASE_DIR, 'manage.py'),
                   'update_metrics', '--source', source, '--job', str(job.pk),
                   '--only', u','.join(codes)]
        if source == 'scholar':
            command += ['--stage', 'quick']
        log = open(os.path.join(BASE_DIR, 'update_jobs.log'), 'ab')
        subprocess.Popen(command, cwd=BASE_DIR, stdout=log,
                         stderr=subprocess.STDOUT, start_new_session=True,
                         close_fds=True)
        started.append(u'%s - %d' % (SOURCE_TITLES[source], len(codes)))

    if started:
        messages.success(request, u'Запущено перевірку: %s. Позначка зникне '
                                  u'сама, якщо дані справді виправлені, і '
                                  u'повернеться, якщо ні.' % u'; '.join(started))
    if queued:
        messages.info(request, u'У черзі: %s. Почнеться само, щойно база '
                               u'звільниться - сторінку тримати відкритою не '
                               u'треба.' % u'; '.join(queued))
    if skipped:
        messages.info(request, u'Не запущено: %s.' % u'; '.join(skipped))
    return redirect('update_dashboard')


@login_required(login_url='/accounts/login/')
def update_dashboard(request):
    """Сторінка, з якої запускають оновлення і дивляться, як воно йде."""
    from django.core.paginator import Paginator

    reap_lost_jobs()

    page = Paginator(UpdateJob.objects.all(), HISTORY_PER_PAGE) \
        .get_page(request.GET.get('page'))

    # Рядки одиничних запусків показують прізвище і ведуть у картку.
    # Науковців беремо одним запитом на сторінку, а не по одному в циклі.
    codes = [job.scientist for job in page if job.scientist]
    people = {}
    if codes:
        people = {s.profile_id: s
                  for s in Scientist.objects.filter(profile_id__in=codes)}
    for job in page:
        job.person = people.get(job.scientist)

    return render(request, 'updatePage.html', {
        'panels': source_panels(),
        'history': page,
        'page_obj': page,
        'default_batch': 0,
        'issues': open_issues(),
        'issues_total': ScientistIssue.objects.filter(
            state='open').count(),
        'issues_fixed': ScientistIssue.objects.filter(
            state='checked').count(),
    })


@login_required(login_url='/accounts/login/')
@require_POST
def update_start(request):
    source = request.POST.get('source')
    if source not in SOURCE_TITLES:
        messages.error(request, u'Невідоме джерело даних.')
        return redirect('update_dashboard')

    reap_lost_jobs()
    if any(j.is_alive for j in UpdateJob.objects.filter(source=source, status='running')):
        messages.info(request, u'Оновлення %s уже виконується.' % SOURCE_TITLES[source])
        return redirect('update_dashboard')

    # Поки Google Scholar показує капчу, запуск не має сенсу: перший же
    # науковець упреться в ту саму капчу, а звернення продовжить блокування.
    # Відмітку ставить той код, який капчу побачив; знімає - кнопка
    # «Перевірити доступ», тобто одне свідоме звернення замість цілої порції.
    if source == 'scholar':
        from app.management.commands.update_metrics import blocked_since
        since = blocked_since('scholar')
        if since is not None:
            messages.error(
                request,
                u'Google Scholar показував капчу о %s, тому запуск скасовано: '
                u'кожне звернення під блокуванням лише продовжує відлік. '
                u'Натисніть «Перевірити доступ» — це одне звернення; '
                u'щойно Google відповість, заборона зніметься сама.'
                % timezone.localtime(since).strftime('%H:%M'))
            return redirect('update_dashboard')

    try:
        limit = max(0, int(request.POST.get('limit') or 0))
    except ValueError:
        limit = 0

    stage = request.POST.get('stage') or ''
    if source != 'scholar':
        stage = ''
    elif stage not in ('quick', 'tail', 'full'):
        stage = 'quick'

    # «Повне» - це не окремий прохід, а два поспіль: спершу швидкий, далі
    # хвіст. Зберігаємо як quick із позначкою, що по завершенні треба ще
    # один; так кожен прохід лишається самостійним записом, і підхоплення
    # після блекауту працює для обох без жодного окремого випадку.
    follow_up = ''
    if stage == 'full':
        stage, follow_up = 'quick', 'tail'

    job = UpdateJob.objects.create(source=source, stage=stage, batch_size=limit,
                                   follow_up=follow_up,
                                   started_by=request.user.get_username())

    # Окремий процес, а не потік: так оновлення переживе і перезапуск
    # воркера gunicorn, і закриту сторінку.
    command = [sys.executable, os.path.join(BASE_DIR, 'manage.py'), 'update_metrics',
               '--source', source, '--limit', str(limit), '--job', str(job.pk)]
    if stage:
        command += ['--stage', stage]
    log = open(os.path.join(BASE_DIR, 'update_jobs.log'), 'ab')
    subprocess.Popen(command, cwd=BASE_DIR, stdout=log, stderr=subprocess.STDOUT,
                     start_new_session=True, close_fds=True)

    what = SOURCE_TITLES[source]
    if stage:
        what = u'%s (%s)' % (what, job.get_stage_display())
    if follow_up:
        what = u'%s, далі сам почнеться другий прохід' % what
    if limit:
        messages.success(request, u'Запущено оновлення %s, порція на %d науковців. '
                                  u'Сторінку можна закрити - процес іде на сервері.'
                         % (what, limit))
    else:
        messages.success(request, u'Запущено оновлення %s по всіх науковцях. '
                                  u'Сторінку можна закрити - процес іде на сервері.'
                         % what)
    return redirect('update_dashboard')


@login_required(login_url='/accounts/login/')
@require_POST
def update_probe(request):
    """Одне-єдине звернення до Google Scholar: пускає він нас чи ні.

    Потрібне, щоб перевіряти блокування, не витрачаючи цілу порцію.
    Поки сервер під обмеженням, кожне зайве звернення лише продовжує його.
    """
    from app.management.commands.update_metrics import (
        ScholarBlocked, clear_blocked, fetch_page, profile_url, read_page,
        scholar_session)

    person = Scientist.objects.filter(draft=False).exclude(google_scholar='') \
                              .exclude(google_scholar__isnull=True).first()
    if person is None:
        messages.error(request, u'Немає жодного науковця з Google Scholar ID.')
        return redirect('update_dashboard')

    try:
        hindex, rows, _ = read_page(
            fetch_page(scholar_session(), profile_url(u'%s' % person.google_scholar)))
    except ScholarBlocked:
        messages.error(request, u'Google Scholar досі показує капчу: сервер під '
                                u'обмеженням. Запускати оновлення зараз не варто - '
                                u'кожне звернення продовжує блокування.')
    except Exception as exc:                           # noqa: BLE001
        messages.error(request, u'Перевірка не вдалася. %s' % describe_update_error(exc))
    else:
        # Google відповів - отже, блокування минуло. Знімаємо заборону,
        # інакше вона трималася б до кінця години даремно.
        clear_blocked('scholar')
        messages.success(request, u'Google Scholar відповідає: профіль %s прочитано '
                                  u'(h-індекс %s, статей на першій сторінці %d). '
                                  u'Можна запускати оновлення.'
                         % (person.profile_id, hindex if hindex is not None else u'?', rows))
    return redirect('update_dashboard')


@login_required(login_url='/accounts/login/')
@require_POST
def update_stop(request, job_id):
    job = UpdateJob.objects.filter(pk=job_id).first()
    if job and job.status == 'running':
        job.stop_requested = True
        # лише одне поле: повний save() затер би лічильники, які саме
        # зараз пише воркер
        job.save(update_fields=['stop_requested'])
        messages.info(request, u'Попросили зупинитись - процес завершиться на '
                               u'поточному науковцеві.')
    return redirect('update_dashboard')


@login_required(login_url='/accounts/login/')
def update_status(request):
    """JSON для сторінки: вона опитує цю адресу і перемальовує смужки."""
    reap_lost_jobs()
    data = {}
    for key in SOURCE_TITLES:
        data[key] = job_to_dict(UpdateJob.objects.filter(source=key).first())
    return JsonResponse({'sources': data, 'now': timezone.localtime().strftime('%H:%M:%S')})


@login_required(login_url='/accounts/login/')
def update_scientists_records(request):
    """Стара адреса.

    Раніше тут був синхронний обхід усіх науковців. Він ходив у Scopus і
    Google Scholar по черзі, вкладався в години, а nginx обриває запит
    раніше - звідси 504 Gateway Time-out, хоча оновлення при цьому ще
    тривало. Тепер це просто перенаправлення на сторінку запусків.
    """
    return redirect('update_dashboard')


# Метод post цього класу ходить у Scopus і Google Scholar і пише результат
# у базу. Поки цього декоратора не було, адреса profile/<id> не мала
# login_required - на відміну від сусідніх report і update_scientists_records -
# і будь-хто міг POST-запитом запускати зовнішні звернення від імені сайту:
# витрачати квоту ключа Scopus, наражати сервер на блокування з боку
# Google Scholar і класти сайт, бо воркерів три, а таймаут 120 секунд.
# GET лишається відкритим: сторінка вченого має бути видна всім.
# Скільки запусків показувати на одній сторінці історії.
HISTORY_PER_PAGE = 50


def describe_update_error(exc):
    """Перетворює виняток зовнішнього API на зрозуміле пояснення."""
    name = type(exc).__name__
    text = str(exc).strip()
    hints = {
        'Scopus401Error': u'Ключ доступу до Scopus API недійсний або не авторизований '
                          u'для цього сервера. Потрібно випустити новий ключ на dev.elsevier.com '
                          u'і прописати його в pybliometrics.cfg.',
        'Scopus403Error': u'Scopus відмовив у доступі: передплата не покриває цей запит.',
        'Scopus404Error': u'Scopus не знайшов автора з таким ідентифікатором. '
                          u'Перевірте Scopus ID у профілі.',
        'Scopus429Error': u'Вичерпано денну квоту запитів до Scopus. Спробуйте завтра.',
        'Scopus500Error': u'Scopus тимчасово недоступний. Спробуйте пізніше.',
        # scholarly кидає саме MaxTriesExceededException; стара назва лишається
        # на випадок іншої версії бібліотеки.
        'MaxTriesExceededException': u'Google Scholar тимчасово блокує запити з цього '
                                     u'сервера (показує captcha). Це минає само за кілька '
                                     u'годин - спробуйте пізніше.',
        'MaxTriesExceededError': u'Google Scholar тимчасово блокує запити з цього '
                                 u'сервера (показує captcha). Це минає само за кілька '
                                 u'годин - спробуйте пізніше.',
        'AttributeError': u'Сторінку профілю Google Scholar не вдалося розібрати: '
                          u'профіль порожній, закритий або ідентифікатор у картці хибний.',
        'ScholarBlocked': u'Google Scholar відповів капчею: сервер потрапив під '
                          u'обмеження за кількістю звернень. Знімається само, але не '
                          u'за годину - іноді за кілька діб, і кожне нове звернення '
                          u'відлік починає спочатку.',
        'ScholarProfileMissing': u'Сторінка відкрилась, але показників на ній немає: '
                                 u'профіль порожній, закритий або ідентифікатор хибний.',
        'WosBlocked': u'Web of Science перестав віддавати сторінки: схоже, сервер \n'
                      u'потрапив під обмеження за кількістю звернень. Оновлення зупинено, \n'
                      u'щоб не погіршити становище - спробуйте за добу.',
        'WosProfileMissing': u'Сторінка Web of Science відкрилась, але блоку показників \n'
                             u'на ній немає: профіль порожній або ідентифікатор ResearcherID хибний.',
        'RenderUnavailable': u'Не відповідає контейнер із браузером (s2m_render), \n'
                             u'через який читаються сторінки Web of Science. Перевірте, \n'
                             u'чи він запущений: docker ps | grep s2m_render.',
        'ConnectionError': u'Не вдалося зв’язатися із сервісом: немає мережі або він не відповідає.',
        'Timeout': u'Сервіс не відповів вчасно. Спробуйте ще раз.',
    }
    hint = hints.get(name)
    if hint:
        return hint + (u' [%s]' % text if text else u'')
    return (u'%s: %s' % (name, text)) if text else name


@method_decorator(login_required(login_url='/accounts/login/'), name='post')
class ProfilePage(View):
    """Сторінка вченого з усіма його даними"""

    def get(self, request, profile_id):
        profile_scientist = Scientist.objects.get(profile_id=profile_id)

        # Ключові слова висять на спеціальностях, тож одне й те саме слово
        # може прийти кілька разів. Збираємо їх в один перелік без повторів;
        # якщо він порожній, шаблон просто не показує цей рядок.
        keywords, seen = [], set()
        for speciality in profile_scientist.speciality.all():
            for keyword in speciality.keyword.all():
                if keyword.keyword_title in seen:
                    continue
                seen.add(keyword.keyword_title)
                keywords.append(keyword)

        # Позначки тягнемо тільки для тих, хто увійшов: гість їх не
        # побачить, а сторінка науковця відкрита всім і відкривається часто.
        issues = []
        if request.user.is_authenticated:
            issues = list(ScientistIssue.objects
                          .filter(profile_id=profile_id, state='open')
                          .order_by('source'))

        context = {
            'scientist': profile_scientist,
            'keywords': keywords,
            'issues': issues,
        }
        return render(request, 'profilePage.html', context)

    # Скільки секунд не чіпати ту саму людину повторно. Захист від
    # подвійного натискання: кожне натискання коштує по одному зверненню
    # до кожної бази. Лічильник живе в пам'яті робітника gunicorn, тож
    # при трьох робітниках захист нестрогий - але від випадкового
    # дубля кліку рятує, а від навмисного спаму рятує вже темп самих баз.
    COOLDOWN = 60
    _last_run = {}


    @staticmethod
    def remember(request, profile, results):
        """Кладе підсумок одиничного запуску в ту саму історію, що й масові."""
        import json

        detail = []
        for item in results:
            row = {'source': item['source'], 'css': item.get('css', '')}
            if item.get('skipped'):
                row['state'] = 'skipped'
                row['error'] = item.get('error', '')
            elif item.get('ok'):
                row['state'] = 'ok'
                row['changes'] = item.get('changes', [])
                if item.get('hint'):
                    row['hint'] = item['hint']
            else:
                row['state'] = 'failed'
                row['error'] = item.get('error', '')
            detail.append(row)

        done = [r for r in results if r.get('ok')]
        broken = [r for r in results if r.get('ok') is False]
        moved = [r for r in done
                 if any(c['was'] != c['now'] for c in r.get('changes', []))]

        name = (u'%s %s %s' % (profile.lastname_uk, profile.firstname_uk,
                               profile.middlename_uk or '')).strip()

        UpdateJob.objects.create(
            source='profile',
            scientist=profile.profile_id,
            status='done' if done else ('failed' if broken else 'done'),
            total=len(done) + len(broken),
            processed=len(done) + len(broken),
            changed=len(moved),
            unchanged=len(done) - len(moved),
            errors=len(broken),
            current_name=name,
            started_by=request.user.get_username(),
            finished=timezone.now(),
            note=(u'Оновлення з картки науковця: %s.'
                  % (u', '.join(r['source'] for r in done) if done
                     else u'жодна база не відповіла')),
            details=json.dumps(detail, ensure_ascii=False),
        )

    def post(self, request, profile_id):
        """Оновлення показників однієї людини: по одному зверненню на базу.

        Раніше Google Scholar тут читався через scholarly, і це було
        небезпечно: бібліотека гортає ВЕСЬ список публікацій з паузами
        в секунду-дві. Профіль на тисячу робіт давав дванадцять звернень
        за двадцять секунд - саме такий темп і приводив до капчі, причому
        на всю університетську адресу. Тепер тут та сама обережна логіка,
        що й у масовому оновленні: одна сторінка - один запит.

        Три бази опитуються паралельно. Вони живуть на різних вузлах
        і одна одній не заважають, тож чекати втричі довше ні до чого:
        сторінка відповідає за час найповільнішої, а не за їхню суму.
        """
        import threading
        import time

        from django.db import connection
        from app.management.commands.update_metrics import (
            Command as UpdateCommand, scholar_session, PAGE_SIZE,
            blocked_since)

        profile = Scientist.objects.get(profile_id=profile_id)

        titles = {'scopus': (u'Scopus', 'src_scopus', 'scopusid',
                             'h_index_scopus', 'scopus_count_pub'),
                  'scholar': (u'Google Scholar', 'src_gs', 'google_scholar',
                              'h_index_google_scholar', 'google_scholar_count_pub'),
                  'wos': (u'Web of Science', 'src_wos', 'publons',
                          'h_index_publons', 'publons_count_pub')}

        # Якщо саме зараз іде масове оновлення по якійсь базі, туди не лізем:
        # масовий прохід витримує паузи навмисне, і позачергове звернення
        # збило б йому весь темп - а саме темп і рятує від блокування.
        busy = set()
        for job in UpdateJob.objects.filter(status='running'):
            if job.is_alive:
                busy.add(job.source)

        # Та сама відмітка про капчу, що й у масовому оновленні. Тут вона
        # особливо доречна: без неї кнопка щоразу витрачала б одне звернення
        # лише на те, щоб знову побачити капчу й додати до блокування.
        held = {}
        since = blocked_since('scholar')
        if since is not None:
            held['scholar'] = since

        now = time.time()
        waited = now - self._last_run.get(profile_id, 0)
        if waited < self.COOLDOWN:
            messages.info(request, u'Цього науковця щойно оновлювали. '
                                   u'Спробуйте за %d с — кожне натискання '
                                   u'коштує звернення до кожної бази.'
                                   % int(self.COOLDOWN - waited))
            return redirect('profile', profile_id=profile_id)
        self._last_run[profile_id] = now

        answers = {}

        def probe(source):
            """Одне звернення до однієї бази. Працює в окремому потоці."""
            try:
                command = UpdateCommand()
                if source == 'scopus':
                    answers[source] = (command.fetch_scopus(profile), None)
                elif source == 'wos':
                    answers[source] = (command.fetch_wos(profile), None)
                else:
                    command.session = scholar_session()
                    answers[source] = (
                        command.fetch_scholar(None, profile, 'quick'), None)
            except Exception as exc:                        # noqa: BLE001
                answers[source] = (None, exc)
            finally:
                # кожен потік відкриває власне з'єднання з базою;
                # не закрити його означає лишити його висіти
                connection.close()

        threads = []
        for source in ('scopus', 'scholar', 'wos'):
            name, css, id_field, _, _ = titles[source]
            if not getattr(profile, id_field):
                continue
            if source in busy or source in held:
                continue
            thread = threading.Thread(target=probe, args=(source,))
            thread.daemon = True
            thread.start()
            threads.append(thread)

        for thread in threads:
            thread.join(timeout=100)

        results = []
        for source in ('scopus', 'scholar', 'wos'):
            name, css, id_field, h_field, pub_field = titles[source]
            ident = getattr(profile, id_field)

            if not ident:
                results.append({'source': name, 'css': css, 'skipped': True,
                                'error': u'Ідентифікатор %s у профілі не '
                                         u'заповнений — оновлювати нічого.' % name})
                continue

            if source in busy:
                results.append({'source': name, 'css': css, 'ident': ident,
                                'skipped': True,
                                'error': u'Саме зараз іде масове оновлення по %s. '
                                         u'Позачергове звернення збило б його темп, '
                                         u'тож цю базу пропущено — дані приїдуть '
                                         u'самі, коли черга дійде до цієї людини.'
                                         % name})
                continue

            if source in held:
                results.append({'source': name, 'css': css, 'ident': ident,
                                'skipped': True,
                                'error': u'%s показував капчу о %s, тож базу '
                                         u'пропущено — зайве звернення лише '
                                         u'продовжило б блокування. Зняти '
                                         u'заборону можна кнопкою «Перевірити '
                                         u'доступ» на сторінці оновлення даних.'
                                         % (name, timezone.localtime(held[source])
                                            .strftime('%H:%M'))})
                continue

            if source not in answers:
                results.append({'source': name, 'css': css, 'ident': ident,
                                'ok': False,
                                'error': u'Запит не встиг завершитись за 100 с.'})
                continue

            value, error = answers[source]
            if error is not None:
                results.append({'source': name, 'css': css, 'ident': ident,
                                'ok': False,
                                'error': describe_update_error(error)})
                continue

            h_now, pub_now = value
            entry = {'source': name, 'css': css, 'ident': ident, 'ok': True,
                     'changes': [
                         {'label': u'h-index', 'was': getattr(profile, h_field),
                          'now': h_now},
                         {'label': u'Публікацій', 'was': getattr(profile, pub_field),
                          'now': pub_now},
                     ]}
            # Великий профіль Google Scholar одним запитом не перелічити:
            # точне число дає окремий прохід «Кількість публікацій».
            if source == 'scholar' and pub_now >= PAGE_SIZE:
                entry['hint'] = (u'Понад %d публікацій — точне число дає окремий '
                                 u'прохід «Кількість публікацій» на сторінці '
                                 u'оновлення. Тут показано не менше ніж.' % PAGE_SIZE)
            setattr(profile, h_field, h_now)
            setattr(profile, pub_field, pub_now)
            results.append(entry)

        profile.save()

        failed = [r for r in results if r.get('ok') is False]
        # Записуємо запуск в історію. Раніше кнопка з картки не лишала
        # жодного сліду, і подивитись, коли людину востаннє чіпали і що
        # тоді відповіла кожна база, не було як.
        self.remember(request, profile, results)

        updated = [r['source'] for r in results if r.get('ok')]
        changed = [r['source'] for r in results
                   if r.get('ok') and any(c['was'] != c['now'] for c in r.get('changes', []))]

        # Нічого не зламалося і нічого не змінилося - не варто гнати людину
        # на окрему сторінку, достатньо смужки над профілем.
        if not failed and not changed:
            if updated:
                messages.info(request, u'Дані вже актуальні, змін немає (%s).'
                              % u', '.join(updated))
            else:
                messages.info(request, u'Оновлювати нічого: у профілі не заповнений '
                                       u'жоден ідентифікатор наукометричної бази.')
            return redirect('profile', profile_id=profile_id)

        if failed:
            status = 'partial' if updated else 'fail'
        else:
            status = 'ok'

        return render(request, 'updateResultPage.html', {
            'scientist': profile,
            'results': results,
            'updated': updated,
            'changed': changed,
            'status': status,
            'failed_count': len(failed),
        })


def information(request):
    """Сторінка довідки"""
    return render(request, 'informationPage.html')


def report(request):
    """Сторінка звітів"""
    return render(request, 'reportPage.html')


@login_required(login_url='/accounts/login/')
def export_xlsx(request):
    '''Генерація файлу .xlsx з данми кожного вченого окрім тих які позначені як draft'''

    # Створюємо  Workbook
    workbook = openpyxl.Workbook()

    # Створюємо лист (worksheet)
    worksheet = workbook.active
    worksheet.title = "Звіт"

    queryset = Scientist.objects.filter(draft=False).prefetch_related(
        'department__faculty').order_by('lastname_uk')

    # Створюємо порожній DataFrame для зберігання даних
    data = pd.DataFrame(columns=['Факультет (Інститут)', 'Кафедра, відділ тощо', 'ПІБ', 'ID Scopus', 'Індекс Гірша Scopus',
                                 'Кількість публікацій Scopus', 'ID Web of Science',
                                 'Індекс Гірша Web of Science', 'Кількість публікацій WoS', 'Публікації Scopus', 'Публікації WoS'])

    # Заповнюємо DataFrame даними із queryset
    for scientist in queryset:

        full_name = ' '.join(
            [scientist.lastname_uk, scientist.firstname_uk, scientist.middlename_uk])
        title_department = scientist.department.title_department if scientist.department else ''
        title_faculty = scientist.department.faculty.title_faculty if scientist.department.faculty else ''

        # Отримуємо всі назви публікацій та об'єднуємо їх в один рядок
        scopus_publication_titles = ',\n'.join(
            [f"{index+1}. {publication.publication_title}" for index, publication in enumerate(scientist.publication_wos.all())])
        wos_publication_titles = ',\n'.join(
            [f"{index+1}. {publication.publication_title}" for index, publication in enumerate(scientist.publication_scopus.all())])

        # Додаємо дані в DataFrame
        data.loc[len(data)] = [title_faculty, title_department, full_name, scientist.scopusid, scientist.h_index_scopus,
                               scientist.scopus_count_pub, scientist.publons, scientist.h_index_publons,
                               scientist.publons_count_pub, scopus_publication_titles, wos_publication_titles]

    # worksheet.column_dimensions.group('A', 'B', hidden=True, outline_level=0)
    worksheet.column_dimensions['A'].width = 40
    worksheet.column_dimensions['B'].width = 35

    # worksheet.column_dimensions.group('C', 'D', hidden=True, outline_level=0)
    worksheet.column_dimensions['C'].width = 40
    worksheet.column_dimensions['D'].width = 18

    # worksheet.column_dimensions.group('E', 'I', hidden=True, outline_level=0)
    worksheet.column_dimensions['E'].width = 18
    worksheet.column_dimensions['F'].width = 18
    worksheet.column_dimensions['G'].width = 18
    worksheet.column_dimensions['H'].width = 18
    worksheet.column_dimensions['I'].width = 18

    # worksheet.column_dimensions.group('J', 'K', hidden=True, outline_level=0)
    worksheet.column_dimensions['J'].width = 85
    worksheet.column_dimensions['K'].width = 85

    # Форматування комірок
    border = Border(left=openpyxl.styles.Side(border_style='thin'), right=openpyxl.styles.Side(
    border_style='thin'), top=openpyxl.styles.Side(border_style='thin'), bottom=openpyxl.styles.Side(border_style='thin'))
    alignment = Alignment(horizontal='center',
                          vertical='center', wrap_text=True)
    font = Font(size=12)

    # Встановлення висоти комірок
    endRow = 800
    for i in range(0, endRow):
        worksheet.row_dimensions[i+1].height = 58

    # Заповнюємо таблицю Excel даними з DataFrame
    start_row_index = 2
    for row in data.itertuples(index=False):
        row_index = start_row_index
        for col_index, value in enumerate(row, start=1):
            cell = worksheet.cell(row=row_index, column=col_index)
            cell.value = value

        start_row_index += 1

    # Застосовуємо форматування для кожного стовпця
    for column in worksheet.columns:
        for cell in column:
            cell.border = border
            cell.alignment = alignment
            cell.font = font

    headers = ['Факультет (Інститут)', 'Кафедра, відділ тощо', 'ПІБ', 'ID Scopus', 'Індекс Гірша Scopus',
               'Кількість публікацій Scopus', 'ID Web of Science',
               'Індекс Гірша Web of Science', 'Кількість публікацій WoS', 'Публікації Scopus', 'Публікації WoS']

    # Застосовуємо форматування для першого рядка
    row_index = 1
    for col_index, header in enumerate(headers, start=1):
        cell = worksheet.cell(row=row_index, column=col_index)
        cell.value = header
        cell.font = Font(bold=True, size=13)

    for cell in worksheet['D'][1:]:
        cell.font = Font(underline='single', color='0563C1')
        cell.hyperlink = f"https://www.scopus.com/authid/detail.uri?authorId={cell.value}"

    for cell in worksheet['G'][1:]:
        cell.font = Font(underline='single', color='0563C1')
        cell.hyperlink = f"https://publons.com/researcher/{cell.value}"

    filename = "Zvit" + datetime.now().strftime("_%d_%m_%Y") + ".xlsx"
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename=%s' % filename
    workbook.save(response)

    return response


@login_required(login_url='/accounts/login/')
def export5_xlsx(request):
    '''Генерація файлу .xlsx з данми кожного вченого окрім тих які позначені як draft'''

    # Створюємо  Workbook
    workbook = openpyxl.Workbook()

    # Створюємо лист (worksheet)
    worksheet = workbook.active
    worksheet.title = "Звіт"

    # Запит на вчених у яких в сумі кількість публікацій вище 5
    filtered_scientists = Scientist.objects.annotate(
        total_publications=F('publons_count_pub') + F('scopus_count_pub')
    ).filter(total_publications__gte=5)

    queryset = filtered_scientists.filter(draft=False).prefetch_related(
        'department__faculty').order_by('lastname_uk')

    # Створюємо порожній DataFrame для зберігання даних
    data = pd.DataFrame(columns=['Факультет (Інститут)', 'Кафедра, відділ тощо', 'ПІБ', 'ID Scopus', 'Індекс Гірша Scopus',
                                 'Кількість публікацій Scopus', 'ID Web of Science',
                                 'Індекс Гірша Web of Science', 'Кількість публікацій WoS', 'Публікації Scopus', 'Публікації WoS'])

    # Заповнюємо DataFrame даними із queryset
    for scientist in queryset:

        full_name = ' '.join(
            [scientist.lastname_uk, scientist.firstname_uk, scientist.middlename_uk])
        title_department = scientist.department.title_department if scientist.department else ''
        title_faculty = scientist.department.faculty.title_faculty if scientist.department.faculty else ''

        # Отримуємо всі назви публікацій та об'єднуємо їх в один рядок
        scopus_publication_titles = ',\n'.join(
            [f"{index+1}. {publication.publication_title}" for index, publication in enumerate(scientist.publication_wos.all())])
        wos_publication_titles = ',\n'.join(
            [f"{index+1}. {publication.publication_title}" for index, publication in enumerate(scientist.publication_scopus.all())])

        # Додаємо дані в DataFrame
        data.loc[len(data)] = [title_faculty, title_department, full_name, scientist.scopusid, scientist.h_index_scopus,
                               scientist.scopus_count_pub, scientist.publons, scientist.h_index_publons,
                               scientist.publons_count_pub, scopus_publication_titles, wos_publication_titles]

    # worksheet.column_dimensions.group('A', 'B', hidden=True, outline_level=0)
    worksheet.column_dimensions['A'].width = 40
    worksheet.column_dimensions['B'].width = 35

    # worksheet.column_dimensions.group('C', 'D', hidden=True, outline_level=0)
    worksheet.column_dimensions['C'].width = 40
    worksheet.column_dimensions['D'].width = 18

    # worksheet.column_dimensions.group('E', 'I', hidden=True, outline_level=0)
    worksheet.column_dimensions['E'].width = 18
    worksheet.column_dimensions['F'].width = 18
    worksheet.column_dimensions['G'].width = 18
    worksheet.column_dimensions['H'].width = 18
    worksheet.column_dimensions['I'].width = 18

    # worksheet.column_dimensions.group('J', 'K', hidden=True, outline_level=0)
    worksheet.column_dimensions['J'].width = 85
    worksheet.column_dimensions['K'].width = 85

    # Форматування комірок
    border = Border(left=openpyxl.styles.Side(border_style='thin'), right=openpyxl.styles.Side(
    border_style='thin'), top=openpyxl.styles.Side(border_style='thin'), bottom=openpyxl.styles.Side(border_style='thin'))
    alignment = Alignment(horizontal='center',
                          vertical='center', wrap_text=True)
    font = Font(size=12)

    # Встановлення висоти комірок
    endRow = 800
    for i in range(0, endRow):
        worksheet.row_dimensions[i+1].height = 58

    # Заповнюємо таблицю Excel даними з DataFrame
    start_row_index = 2
    for row in data.itertuples(index=False):
        row_index = start_row_index
        for col_index, value in enumerate(row, start=1):
            cell = worksheet.cell(row=row_index, column=col_index)
            cell.value = value

        start_row_index += 1

    # Застосовуємо форматування для кожного стовпця
    for column in worksheet.columns:
        for cell in column:
            cell.border = border
            cell.alignment = alignment
            cell.font = font

    headers = ['Факультет (Інститут)', 'Кафедра, відділ тощо', 'ПІБ', 'ID Scopus', 'Індекс Гірша Scopus',
               'Кількість публікацій Scopus', 'ID Web of Science',
               'Індекс Гірша Web of Science', 'Кількість публікацій WoS', 'Публікації Scopus', 'Публікації WoS']

    # Застосовуємо форматування для першого рядка
    row_index = 1
    for col_index, header in enumerate(headers, start=1):
        cell = worksheet.cell(row=row_index, column=col_index)
        cell.value = header
        cell.font = Font(bold=True, size=13)

    for cell in worksheet['D'][1:]:
        cell.font = Font(underline='single', color='0563C1')
        cell.hyperlink = f"https://www.scopus.com/authid/detail.uri?authorId={cell.value}"

    for cell in worksheet['G'][1:]:
        cell.font = Font(underline='single', color='0563C1')
        cell.hyperlink = f"https://publons.com/researcher/{cell.value}"

    filename = "Zvit5" + datetime.now().strftime("_%d_%m_%Y") + ".xlsx"
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename=%s' % filename
    workbook.save(response)

    return response


@login_required(login_url='/accounts/login/')
def naukometria_xlsx(request):
    '''Генерація файлу .xlsx з данми кожного вченого окрім тих які позначені як draft'''

    # Створюємо  Workbook
    workbook = openpyxl.Workbook()

    # Створюємо лист (worksheet)
    worksheet = workbook.active
    worksheet.title = "Наукометрія"

    queryset = Scientist.objects.filter(draft=False).prefetch_related(
        'department__faculty__institute').order_by('lastname_uk')

    # Створюємо порожній DataFrame для зберігання даних
    data = pd.DataFrame(columns=['Інститут', 'Кафедра', 'ПІБ', 'Штат', 'Ступінь', 'Посади', 'Google Scholar', 'GS h-index', 'Кількість публікацій GS',
                        'ORCID', 'ID Scopus', 'Scopus h-index', 'Кількість публікацій Scopus', 'Researcher ID', 'WoS h-index', 'Кількість публікацій WoS'])

    # Заповнюємо DataFrame даними із queryset
    for scientist in queryset:

        full_name = ' '.join(
            [scientist.lastname_uk, scientist.firstname_uk, scientist.middlename_uk, scientist.profile_id])
        title_department = scientist.department.title_department if scientist.department else ''
        title_institute = scientist.department.faculty.institute.abbreviation if scientist.department.faculty.institute else ''
        title_degree = scientist.degree.title_degree if scientist.degree else ''
        title_post = scientist.post.title_post if scientist.post else ''

        if len(data) > 0:
            data.loc[len(data)] = [title_institute, title_department, full_name, scientist.staff, title_degree, title_post, scientist.google_scholar, scientist.h_index_google_scholar, scientist.google_scholar_count_pub, scientist.orcid, scientist.scopusid, scientist.h_index_scopus,
                                   scientist.scopus_count_pub, scientist.publons, scientist.h_index_publons,
                                   scientist.publons_count_pub]
        else:
            data.loc[0] = [title_institute, title_department, full_name, scientist.staff, title_degree, title_post, scientist.google_scholar, scientist.h_index_google_scholar, scientist.google_scholar_count_pub, scientist.orcid, scientist.scopusid, scientist.h_index_scopus,
                           scientist.scopus_count_pub, scientist.publons, scientist.h_index_publons,
                           scientist.publons_count_pub]

    # worksheet.column_dimensions.group('A', 'B', hidden=True, outline_level=0)
    worksheet.column_dimensions['A'].width = 18
    worksheet.column_dimensions['B'].width = 18

    # worksheet.column_dimensions.group('C', 'D', hidden=True, outline_level=0)
    worksheet.column_dimensions['C'].width = 40
    worksheet.column_dimensions['D'].width = 12
    worksheet.column_dimensions['E'].width = 14

    # worksheet.column_dimensions.group('E', 'I', hidden=True, outline_level=0)
    worksheet.column_dimensions['F'].width = 12
    worksheet.column_dimensions['G'].width = 10
    worksheet.column_dimensions['H'].width = 10
    worksheet.column_dimensions['I'].width = 16
    worksheet.column_dimensions['J'].width = 22
    worksheet.column_dimensions['K'].width = 15

    # worksheet.column_dimensions.group('J', 'K', hidden=True, outline_level=0)
    worksheet.column_dimensions['L'].width = 12
    worksheet.column_dimensions['M'].width = 16
    worksheet.column_dimensions['N'].width = 16
    worksheet.column_dimensions['O'].width = 10
    worksheet.column_dimensions['P'].width = 16

    # Форматування комірок
    border = Border(left=openpyxl.styles.Side(border_style='thin'), right=openpyxl.styles.Side(
        border_style='thin'), top=openpyxl.styles.Side(border_style='thin'), bottom=openpyxl.styles.Side(border_style='thin'))
    alignment = Alignment(horizontal='center',
                          vertical='center', wrap_text=True)
    font = Font(size=12)

    # Встановлення висоти комірок
    endRow = 800
    for i in range(0, endRow):
        worksheet.row_dimensions[i+1].height = 58

    # Заповнюємо таблицю Excel даними з DataFrame
    start_row_index = 2
    for row in data.itertuples(index=False):
        row_index = start_row_index
        for col_index, value in enumerate(row, start=1):
            cell = worksheet.cell(row=row_index, column=col_index)
            cell.value = value

        start_row_index += 1

    # Застосовуємо форматування для кожного стовпця
    for column in worksheet.columns:
        for cell in column:
            cell.border = border
            cell.alignment = alignment
            cell.font = font

    headers = ['Інститут', 'Кафедра', 'ПІБ', 'Штат', 'Ступінь', 'Посади', 'Google Scholar', 'GS h-index', 'Кількість публікацій GS', 'ORCID',
               'ID Scopus', 'Scopus h-index', 'Кількість публікацій Scopus', 'Researcher ID', 'WoS h-index', 'Кількість публікацій WoS']

    # Застосовуємо форматування для першого рядка
    row_index = 1
    for col_index, header in enumerate(headers, start=1):
        cell = worksheet.cell(row=row_index, column=col_index)
        cell.value = header
        cell.font = Font(bold=True, size=12)

    for cell in worksheet['A'][1:]:
        cell.font = Font(size=11)

    for cell in worksheet['B'][1:]:
        cell.font = Font(size=10)

    for cell in worksheet['C'][1:]:
        cell.font = Font(color='5c8fad')
        cell.hyperlink = f"https://s2m.ontu.edu.ua/profile/{cell.value[-4:]}"
        cell.value = cell.value[:-5]
    
    for cell in worksheet['D'][1:]:
        if cell.value == 1:
            cell.value = 'Так'
        else:
            cell.value = 'Ні'
        cell.font = Font(size=10)
        
    
    for cell in worksheet['E'][1:]:
        cell.font = Font(size=10)

    for cell in worksheet['F'][1:]:
        cell.font = Font(size=10)

    for cell in worksheet['G'][1:]:
        cell.font = Font(underline='single', color='0563C1')
        cell.hyperlink = f"https://scholar.google.com/citations?user={cell.value}"
        if cell.value:
            cell.value = 'GS Link'

    for cell in worksheet['J'][1:]:
        cell.font = Font(size=11, underline='single', color='0563C1')
        cell.hyperlink = f"https://orcid.org/{cell.value}"

    for cell in worksheet['K'][1:]:
        cell.font = Font(underline='single', color='0563C1')
        cell.hyperlink = f"https://www.scopus.com/authid/detail.uri?authorId={cell.value}"

    for cell in worksheet['N'][1:]:
        cell.font = Font(underline='single', color='0563C1')
        cell.hyperlink = f"https://publons.com/researcher/{cell.value}"

    filename = "Scientometrics" + datetime.now().strftime("_%d_%m_%Y") + ".xlsx"
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename=%s' % filename
    workbook.save(response)

    return response