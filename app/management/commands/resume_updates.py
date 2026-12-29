# -*- coding: utf-8 -*-
"""Підхоплює оновлення, перервані вимкненням сервера.

Під час блекауту сервер гасне разом із процесом оновлення. Рядок у базі
лишається у стані «виконується», хоча живого процесу вже немає. Ця команда
запускається з cron раз на чверть години: позначає такі запуски як перервані
і стартує продовження на ту кількість науковців, яку не встигли пройти.

Шукати, на кому саме спинились, не треба: команда update_metrics бере тих,
кого найдовше не оновлювали, а вже оброблені мають свіжу дату. Тому
продовження саме собою починається з потрібного місця.

    python3 manage.py resume_updates
"""
import os
import subprocess
import sys
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from app.models import UpdateJob

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

# Запуск, що зник більш ніж тиждень тому, продовжувати вже немає сенсу:
# за цей час його або запустили заново руками, або він просто застарів.
MAX_AGE = timedelta(days=7)
DEAD_AFTER = timedelta(minutes=3)


class Command(BaseCommand):
    help = 'Відновлює оновлення, перервані перезапуском або вимкненням сервера'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true',
                            help='лише показати, що буде зроблено')

    def handle(self, *args, **options):
        dry = options['dry_run']

        # 1. Ознака життя оновлюється після кожного науковця. Якщо її немає
        #    понад три хвилини - процесу вже точно немає.
        dead = UpdateJob.objects.filter(status='running',
                                        heartbeat__lt=timezone.now() - DEAD_AFTER)
        for job in dead:
            self.stdout.write('перервано: #%d %s, пройдено %d з %d'
                              % (job.pk, job.get_source_display(), job.processed, job.total))
            if dry:
                continue
            job.status = 'lost'
            job.finished = timezone.now()
            job.current_name = ''
            job.note = (u'Запуск перервано: сервер вимкнувся або контейнер '
                        u'перезапустили. Пройдено %d з %d, усе оброблене лишилось '
                        u'у базі.' % (job.processed, job.total))
            job.save()

        # 2. Продовжуємо те, що обірвалось.
        fresh = timezone.now() - MAX_AGE
        for job in UpdateJob.objects.filter(status='lost', started__gte=fresh).order_by('started'):
            if job.source == 'wos':
                continue
            if UpdateJob.objects.filter(resumed_from=job).exists():
                continue                       # уже підхопили раніше

            planned = job.batch_size or job.total
            remaining = planned - job.processed
            if remaining <= 0:
                continue

            alive = [j for j in UpdateJob.objects.filter(source=job.source, status='running')
                     if j.is_alive]
            if alive:
                self.stdout.write('по %s уже щось іде - продовження відкладено'
                                  % job.get_source_display())
                continue

            self.stdout.write('продовжую #%d (%s): лишилось %d'
                              % (job.pk, job.get_source_display(), remaining))
            if dry:
                continue

            new = UpdateJob.objects.create(source=job.source, stage=job.stage,
                                           batch_size=remaining,
                                           started_by=u'авто, після перезапуску',
                                           resumed_from=job)
            command = [sys.executable, os.path.join(BASE_DIR, 'manage.py'), 'update_metrics',
                       '--source', job.source, '--limit', str(remaining), '--job', str(new.pk)]
            if job.stage:
                command += ['--stage', job.stage]
            log = open(os.path.join(BASE_DIR, 'update_jobs.log'), 'ab')
            subprocess.Popen(command, cwd=BASE_DIR, stdout=log, stderr=subprocess.STDOUT,
                             start_new_session=True, close_fds=True)
            self.stdout.write('   запущено як #%d' % new.pk)

        if not dead and not UpdateJob.objects.filter(status='lost', started__gte=fresh).exists():
            self.stdout.write('перерваних запусків немає')
