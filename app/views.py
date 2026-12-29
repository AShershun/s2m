import pandas as pd
import scholarly, openpyxl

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
from .models import Scientist, UpdateJob, UpdateJobError
from openpyxl.styles import Alignment, Font, Border
from pybliometrics.scopus import *
from wos import *
from scholarly import scholarly



class MainPage(View):
    """Отримання даних вчених для побудови графіку"""

    def get(self, request):
        google_scholar_h = Scientist.objects.all().order_by('-h_index_google_scholar', 'lastname_uk').filter(h_index_google_scholar__isnull=False, draft=False)[:10]
        scopus_h = Scientist.objects.all().order_by('-h_index_scopus', 'lastname_uk').filter(h_index_scopus__isnull=False, draft=False)[:10]
        publons_h = Scientist.objects.all().order_by('-h_index_publons', 'lastname_uk').filter(h_index_publons__isnull=False, draft=False)[:10]
        publons = Scientist.objects.all().order_by('-publons_count_pub', 'lastname_uk').filter(publons_count_pub__isnull=False, draft=False)[:10]
        scopus = Scientist.objects.all().order_by('-scopus_count_pub', 'lastname_uk').filter(scopus_count_pub__isnull=False, draft=False)[:10]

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


class ScientistsPage(ListView):
    """Перелік вчених"""

    model = Scientist
    queryset = Scientist.objects.order_by('lastname_uk').filter(draft=False)
    context_object_name = "scientist_list"
    template_name = "scientistsPage.html"
    paginate_by = 20

    def get_context_data(self, *args, **kwargs):
        context = super().get_context_data(*args, **kwargs)
        context['scientists_counter'] = self.queryset.count()
        context['form'] = SelectForm(initial={
            'select': self.request.GET.get('select', ''),
        })

        return context


class Search(ListView):
    """Пошук вчених та сортування за ознаками"""

    context_object_name = "scientist_list"
    paginate_by = 25
    template_name = "scientistsPage.html"

    def get_queryset(self):
        queryset = Scientist.objects.filter(draft=False)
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
        PAGE_SIZE, QUICK_PAUSE, TAIL_PAUSE)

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
        panels.append(panel)
    return panels


@login_required(login_url='/accounts/login/')
def update_dashboard(request):
    """Сторінка, з якої запускають оновлення і дивляться, як воно йде."""
    reap_lost_jobs()
    return render(request, 'updatePage.html', {
        'panels': source_panels(),
        'history': UpdateJob.objects.all()[:12],
        'default_batch': 0,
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

    try:
        limit = max(0, int(request.POST.get('limit') or 0))
    except ValueError:
        limit = 0

    stage = request.POST.get('stage') or ''
    if source != 'scholar':
        stage = ''
    elif stage not in ('quick', 'tail'):
        stage = 'quick'

    job = UpdateJob.objects.create(source=source, stage=stage, batch_size=limit,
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
        ScholarBlocked, fetch_page, profile_url, read_page, scholar_session)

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

        context = {
            'scientist': profile_scientist,
            'keywords': keywords,
        }
        return render(request, 'profilePage.html', context)

    def post(self, request, profile_id):
        """Оновлення наукометричних показників.

        Збій однієї бази більше не зупиняє решту: кожне джерело обробляється
        окремо, успішні зміни зберігаються, а підсумок показується користувачу.
        """
        profile = Scientist.objects.get(profile_id=profile_id)
        results = []

        # --- Scopus ---------------------------------------------------------
        if profile.scopusid:
            entry = {'source': u'Scopus', 'css': 'src_scopus', 'ident': profile.scopusid}
            try:
                author = AuthorRetrieval(profile.scopusid, refresh=True)
                entry['changes'] = [
                    {'label': u'h-index', 'was': profile.h_index_scopus, 'now': author.h_index},
                    {'label': u'Публікацій', 'was': profile.scopus_count_pub, 'now': author.document_count},
                ]
                profile.h_index_scopus = author.h_index
                profile.scopus_count_pub = author.document_count
                profile.save()
                entry['ok'] = True
            except Exception as e:
                entry['ok'] = False
                entry['error'] = describe_update_error(e)
            results.append(entry)
        else:
            results.append({'source': u'Scopus', 'css': 'src_scopus', 'skipped': True,
                            'error': u'Scopus ID у профілі не заповнений — оновлювати нічого.'})

        # --- Google Scholar --------------------------------------------------
        if profile.google_scholar:
            entry = {'source': u'Google Scholar', 'css': 'src_gs', 'ident': profile.google_scholar}
            try:
                author = scholarly.search_author_id(u'%s' % profile.google_scholar)
                author = scholarly.fill(author, sections=['indices', 'publications'])
                entry['changes'] = [
                    {'label': u'h-index', 'was': profile.h_index_google_scholar, 'now': author['hindex']},
                    {'label': u'Публікацій', 'was': profile.google_scholar_count_pub,
                     'now': len(author['publications'])},
                ]
                profile.h_index_google_scholar = author['hindex']
                profile.google_scholar_count_pub = len(author['publications'])
                profile.save()
                entry['ok'] = True
            except Exception as e:
                entry['ok'] = False
                entry['error'] = describe_update_error(e)
            results.append(entry)
        else:
            results.append({'source': u'Google Scholar', 'css': 'src_gs', 'skipped': True,
                            'error': u'Ідентифікатор Google Scholar у профілі не заповнений.'})

        # --- Web of Science ---------------------------------------------------
        # Автоматичне оновлення через API не підключене, дані заводяться вручну.
        results.append({'source': u'Web of Science', 'css': 'src_wos', 'skipped': True,
                        'error': u'Автоматичне оновлення не підключене: показники WoS '
                                 u'заводяться вручну або імпортом.'})

        failed = [r for r in results if r.get('ok') is False]
        updated = [r['source'] for r in results if r.get('ok')]
        changed = [r['source'] for r in results
                   if r.get('ok') and any(c['was'] != c['now'] for c in r.get('changes', []))]

        # Нічого не зламалося і нічого не змінилося - не варто гнати людину
        # на окрему сторінку, достатньо смужки над профілем.
        if not failed and not changed:
            if updated:
                messages.info(request, u'Дані вже актуальні, змін немає (%s).' % u', '.join(updated))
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