from datetime import timedelta

from django.db import models
from django.urls.base import reverse
from django.utils import timezone


class Institute(models.Model):
    id_institute = models.AutoField(primary_key=True)
    title_institute = models.CharField('Назва', unique=True, max_length=300)
    abbreviation = models.CharField('Абревіатура', unique=True, max_length=50)

    class Meta:
        managed = False
        db_table = 'institute'
        verbose_name = 'Інститут'
        verbose_name_plural = 'Інститути'

    def __str__(self):
        return self.title_institute


class Faculty(models.Model):
    id_faculty = models.AutoField(primary_key=True)
    title_faculty = models.CharField('Назва', unique=True, max_length=300)
    institute = models.ForeignKey('Institute', on_delete=models.CASCADE, db_column='institute', to_field='id_institute',
                                  verbose_name="Інститут")
    abbreviation = models.CharField('Абревіатура', unique=True, max_length=50)

    class Meta:
        managed = False
        db_table = 'faculty'
        verbose_name = 'Факультет'
        verbose_name_plural = 'Факультети'

    def __str__(self):
        return self.title_faculty


class Department(models.Model):
    id_department = models.AutoField(primary_key=True)
    title_department = models.CharField('Назва', unique=True, max_length=300)
    abbreviation = models.CharField('Абревіатура', unique=True, max_length=50, blank=True, null=True)
    faculty = models.ForeignKey('Faculty', on_delete=models.CASCADE, db_column='faculty', to_field='id_faculty',
                                verbose_name="Факультет")

    class Meta:
        managed = False
        ordering = ('title_department',)
        db_table = 'department'
        verbose_name = 'Кафедра'
        verbose_name_plural = 'Кафедри'

    def __str__(self):
        return self.title_department


class Degree(models.Model):
    id_degree = models.AutoField(primary_key=True)
    title_degree = models.CharField('Назва', unique=True, max_length=200)

    class Meta:
        managed = False
        ordering = ('title_degree',)
        db_table = 'degree'
        verbose_name = 'Наукова ступінь'
        verbose_name_plural = 'Наукові ступені'

    def __str__(self):
        return self.title_degree


class Post(models.Model):
    id_post = models.AutoField(primary_key=True)
    title_post = models.CharField('Назва', unique=True, max_length=300)

    class Meta:
        managed = False
        db_table = 'post'
        verbose_name = 'Посада'
        verbose_name_plural = 'Посади'

    def __str__(self):
        return self.title_post


class Rank(models.Model):
    id_rank = models.AutoField(primary_key=True)
    title_rank = models.CharField('Назва', unique=True, max_length=200)

    class Meta:
        managed = False
        db_table = 'rank'
        verbose_name = 'Наукове звання'
        verbose_name_plural = 'Наукові звання'

    def __str__(self):
        return '%s' % self.title_rank


class Scientist(models.Model):
    id_scientist = models.AutoField(primary_key=True)
    lastname_uk = models.CharField('Прізвище', max_length=200)
    firstname_uk = models.CharField('Ім\'я', max_length=100)
    middlename_uk = models.CharField('Ім\'я по-батькові', max_length=100)
    lastname_en = models.CharField('Прізвище (англ.)', max_length=200)
    firstname_en = models.CharField('Ім\'я (англ.)', max_length=100)
    email = models.EmailField('E-mail', max_length=300, blank=True)
    department = models.ForeignKey('Department', on_delete=models.CASCADE, db_column='department',
                                   to_field='id_department', verbose_name="Кафедра")
    rank = models.ForeignKey('Rank', on_delete=models.CASCADE, db_column='rank', to_field='id_rank',
                             blank=True, null=True,
                             verbose_name="Наукове звання")
    degree = models.ForeignKey('Degree', on_delete=models.CASCADE, db_column='degree', to_field='id_degree', blank=True, null=True,
                               verbose_name="Наукова ступінь")
    post = models.ForeignKey('Post', on_delete=models.CASCADE, db_column='post', to_field='id_post', blank=True, null=True,
                             verbose_name="Посада")
    speciality = models.ManyToManyField('Speciality', blank=True, verbose_name="Спеціальність")
    work_state = models.ForeignKey('WorkState', on_delete=models.CASCADE, db_column='work_state', to_field='id_state',
                                   null=True,
                                   verbose_name="Робочий статус", default="Працює")
    orcid = models.CharField('ORCID', max_length=25, help_text="0000-0002-1398-1472", blank=True)
    google_scholar = models.CharField('Google Scholar', max_length=200, blank=True, null=False, unique=False,
                                      help_text="У GS ID можуть бути знаки \"-\", \"_\" на початку, або всередені (приклад -\"_EF1_85cAAAAJ\"), копіюємо код у в адресному рядку після \'?user=\'")
    h_index_google_scholar = models.PositiveSmallIntegerField('h-індекс Google Scholar', blank=True, default=0)
    google_scholar_count_pub = models.PositiveSmallIntegerField('Кількість публікацій Google Scholar', blank=True, default=0)
    publons = models.CharField('Web of Science', max_length=100, blank=True, null=False, unique=False, help_text="Приклад: 799072, останні цифри після слешу \'/\' у адресному рядку профіля")
    h_index_publons = models.PositiveSmallIntegerField('h-індекс WoS', default=0)
    publons_count_pub = models.PositiveSmallIntegerField('Кількість публікацій WoS', default=0)
    scopusid = models.CharField('Scopus ID', max_length=200, blank=True, null=False, unique=False,
                                help_text="Приклад: 24337331300, останні цифри після \'?authorId=\' у адресному рядку профіля")
    h_index_scopus = models.PositiveSmallIntegerField('h-індекс Scopus', blank=True, default=0)
    scopus_count_pub = models.PositiveSmallIntegerField('Кількість публікацій Scopus', blank=True, default=0)
    publication_wos = models.ManyToManyField('PublicationWos', blank=True, verbose_name="Публікації WoS")
    publication_scopus = models.ManyToManyField('PublicationScopus', blank=True, verbose_name="Публікації Scopus")
    date_update = models.DateField("Дата оновленя", auto_now=True, null=False)
    profile_id = models.CharField('Код користувача', max_length=4, editable=True, unique=True, blank=True)
    draft = models.BooleanField('Чернетка', default=False)
    staff = models.BooleanField('У штаті', default=False)
    
    class Meta:
        managed = False
        db_table = 'scientist'
        verbose_name = 'Науковець'
        verbose_name_plural = 'Науковці'
        

    def save(self, *args, **kwargs):
        super(Scientist, self).save()
        if not self.profile_id:
            self.profile_id = str(self.id_scientist)
            self.profile_id = self.profile_id.zfill(4)
            super(Scientist, self).save()

    def get_absolute_url(self):
        return reverse("profile", kwargs={"profile_id": self.profile_id})
    

    def __str__(self):
        return '%s %s %s' % (self.lastname_uk, self.firstname_uk, self.middlename_uk)


class PublicationScopus(models.Model):
    id_publication = models.AutoField(primary_key=True, db_column='id_publication')
    publication_title = models.CharField('Публікація Scopus', unique=True, max_length=1000)
    doi = models.CharField('DOI Публікації Scopus', blank=True, max_length=200)
    link = models.CharField('Посилання на публікацію Scopus', blank=True, max_length=500)

    class Meta:
        managed = False
        db_table = 'publication_scopus'
        verbose_name = 'Публікація Scopus'
        verbose_name_plural = 'Публікації Scopus'

    def __str__(self):
        return '%s' % self.publication_title


class ScientistPublicationScopus(models.Model):
    publicationscopus_id = models.AutoField(primary_key=True, null=False, db_column='publicationscopus_id')
    scientist_id = models.ForeignKey(Scientist, db_column='scientist_id', on_delete=models.CASCADE, null=True,
                                     to_field='id_scientist', verbose_name="Науковець")
    publication_id = models.ForeignKey(PublicationScopus, db_column='publication_id', on_delete=models.CASCADE, null=True,
                                      to_field='id_publication', verbose_name="Публікація Scopus")

    class Meta:
        managed = False
        db_table = 'scientist_publication_scopus'
        verbose_name = 'Науковець - Публікація Scopus'
        verbose_name_plural = 'Науковці - Публікації Scopus'


class PublicationWos(models.Model):
    id_publication = models.AutoField(primary_key=True, db_column='id_publication')
    publication_title = models.CharField('Публікації WoS', unique=True, max_length=1000)
    doi = models.CharField('DOI Публікації WoS', blank=True, null=True, max_length=200)
    link = models.CharField('Посилання на публікацію Scopus', blank=True, null=True, max_length=500)

    class Meta:
        managed = False
        db_table = 'publication_wos'
        verbose_name = 'Публікація WoS'
        verbose_name_plural = 'Публікації WoS'

    def __str__(self):
        return '%s' % self.publication_title


class ScientistPublicationWos(models.Model):
    publicationwos_id = models.AutoField(primary_key=True, null=False)
    scientist_id = models.ForeignKey(Scientist, db_column='scientist_id', on_delete=models.CASCADE, null=True,
                                     to_field='id_scientist', verbose_name="Науковець")
    publication_id = models.ForeignKey(PublicationWos, db_column='publication_id', on_delete=models.CASCADE, null=True,
                                      to_field='id_publication', verbose_name="Публікація Wos")

    class Meta:
        managed = False
        db_table = 'scientist_publication_wos'
        verbose_name = 'Науковець - Публікація WoS'
        verbose_name_plural = 'Науковці - Публікації WoS'


class Speciality(models.Model):
    id_speciality = models.AutoField(primary_key=True)
    speciality_title = models.CharField('Назва', unique=True, max_length=200, null=False)
    speciality_code = models.CharField('Код спеціальності', unique=True, max_length=20)
    keyword = models.ManyToManyField('Keyword', blank=True, verbose_name="Ключеве слово")

    class Meta:
        managed = False
        ordering = ('speciality_title',)
        db_table = 'speciality'
        verbose_name = 'Спеціальність'
        verbose_name_plural = 'Спеціальності'

    def __str__(self):
        return '%s' ' ' '%s' % (self.speciality_code, self.speciality_title)


class ScientistSpeciality(models.Model):
    id = models.AutoField(primary_key=True)
    scientist_id = models.ForeignKey(Scientist, db_column='scientist_id', on_delete=models.CASCADE, null=True,
                                     to_field='id_scientist', verbose_name="Науковець")
    speciality_id = models.ForeignKey(Speciality, db_column='speciality_id', on_delete=models.CASCADE, null=True,
                                      to_field='id_speciality', verbose_name="Спеціальність")

    class Meta:
        managed = False
        db_table = 'scientist_speciality'
        verbose_name = 'Науковець - Спеціальність'
        verbose_name_plural = 'Науковці - Спеціальності'


class Keyword(models.Model):
    id_keyword = models.AutoField(primary_key=True)
    keyword_title = models.CharField('Назва', unique=True, max_length=200)

    class Meta:
        managed = False
        ordering = ('keyword_title',)
        db_table = 'keyword'
        verbose_name = 'Ключове слово'
        verbose_name_plural = 'Ключові слова'

    def __str__(self):
        return '%s' % self.keyword_title


class SpecialityKeyword(models.Model):
    id = models.AutoField(primary_key=True)
    speciality_id = models.ForeignKey(Speciality, db_column='speciality_id', on_delete=models.CASCADE, null=True,
                                      to_field='id_speciality', verbose_name="Спеціальність")
    keyword_id = models.ForeignKey(Keyword, db_column='keyword_id', on_delete=models.CASCADE, null=True,
                                   to_field='id_keyword', verbose_name="Ключево слово")

    class Meta:
        managed = False
        db_table = 'speciality_keyword'
        verbose_name = 'Спеціальність - Ключево слово'
        verbose_name_plural = 'Спеціальності - Ключеві слова'


class WorkState(models.Model):
    id_state = models.AutoField(primary_key=True)
    title_work_state = models.CharField('Назва статусу', unique=True, max_length=150)

    class Meta:
        managed = False
        db_table = 'work_state'
        verbose_name = 'Робочий статус'
        verbose_name_plural = 'Робочий статус'

    def __str__(self):
        return '%s' % self.title_work_state

class UpdateJob(models.Model):
    """Один запуск оновлення: хто, коли, що саме і як просувається.

    Стан лежить у базі, а не в пам'яті процесу, тому сторінку можна
    перезавантажити чи закрити - прогрес не губиться. Воркерів три,
    і кожен бачить ту саму картину.
    """
    SOURCES = (
        ('scopus', 'Scopus'),
        ('scholar', 'Google Scholar'),
        ('wos', 'Web of Science'),
        # Запуск кнопкою в картці науковця: одна людина, усі її бази разом.
        ('profile', 'Один науковець'),
    )
    STATUSES = (
        ('queued', 'У черзі'),
        ('running', 'Виконується'),
        ('done', 'Завершено'),
        ('stopped', 'Зупинено'),
        ('blocked', 'Зупинено через відмови'),
        ('failed', 'Збій'),
        ('lost', 'Перервано'),
    )

    STAGES = (
        ('', ''),
        ('quick', 'h-індекс усім'),
        ('tail', 'кількість публікацій'),
    )

    id_job = models.AutoField(primary_key=True)
    source = models.CharField('Джерело', max_length=20, choices=SOURCES)
    stage = models.CharField('Прохід', max_length=10, choices=STAGES, blank=True, default='')
    status = models.CharField('Стан', max_length=20, choices=STATUSES, default='running')
    total = models.IntegerField('Усього', default=0)
    processed = models.IntegerField('Оброблено', default=0)
    changed = models.IntegerField('Змінено', default=0)
    unchanged = models.IntegerField('Без змін', default=0)
    errors = models.IntegerField('Помилок', default=0)
    batch_size = models.IntegerField('Розмір порції', default=0)
    current_name = models.CharField('Зараз обробляється', max_length=250, blank=True, default='')
    # Код профілю того, кого обробляють зараз: щоб ім'я на картці
    # можна було зробити посиланням, не шукаючи людину за прізвищем.
    current_profile = models.CharField('Код профілю', max_length=4, blank=True, default='')
    note = models.TextField('Примітка', blank=True, default='')
    started_by = models.CharField('Запустив', max_length=150, blank=True, default='')
    started = models.DateTimeField('Початок', default=timezone.now)
    heartbeat = models.DateTimeField('Ознака життя', default=timezone.now)
    finished = models.DateTimeField('Кінець', null=True, blank=True)
    stop_requested = models.BooleanField('Попросили зупинити', default=False)
    # Заповнюється, коли запуск перервався через вимкнення сервера і його
    # підхопив наступний: так видно весь ланцюжок, а не обрубок.
    resumed_from = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True,
                                     db_column='resumed_from', related_name='continued_by',
                                     verbose_name='Продовжує запуск')
    # Для запуску з картки науковця: чий саме профіль оновлювали
    # і що вийшло по кожній базі. details - це JSON списком, а не
    # окрема таблиця: запис один на запуск, і зв'язки тут зайві.
    # Який прохід запустити після цього: так зроблене «повне оновлення».
    follow_up = models.CharField('Потім прохід', max_length=10, blank=True, default='')
    # Кого саме брати: коди профілів через кому. Порожньо - усіх, кого час.
    # Тримаємо на запуску, а не лише в рядку команди, щоб той, хто візьме
    # його з черги пізніше, знав склад без здогадок.
    only_list = models.TextField('Лише ці профілі', blank=True, default='')
    scientist = models.CharField('Науковець', max_length=8, blank=True, default='')
    details = models.TextField('Подробиці по базах', blank=True, default='')

    class Meta:
        managed = False
        db_table = 'update_job'
        ordering = ('-started',)
        verbose_name = 'Оновлення наукометрії'
        verbose_name_plural = 'Оновлення наукометрії'

    def __str__(self):
        return '%s %s (%s)' % (self.get_source_display(), self.started, self.status)

    @property
    def detail_list(self):
        """Розбирає details у список словників; поламаний JSON не валить сторінку."""
        if not self.details:
            return []
        import json
        try:
            value = json.loads(self.details)
        except ValueError:
            return []
        return value if isinstance(value, list) else []

    @property
    def is_single(self):
        return self.source == 'profile'

    @property
    def is_alive(self):
        """Чи справді процес живий.

        Контейнер могли перезапустити посеред роботи - тоді рядок навіки
        лишився б у стані 'running'. Вважаємо живим, якщо ознака життя
        свіжіша за три хвилини.
        """
        if self.status != 'running':
            return False
        return (timezone.now() - self.heartbeat).total_seconds() < 180

    @property
    def percent(self):
        if not self.total:
            return 0
        return int(round(100.0 * self.processed / self.total))

    @property
    def seconds_left(self):
        """Скільки ще йти, за власним темпом цього запуску.

        Рахуємо не за сталою паузою, а за тим, скільки часу насправді
        пішло на вже оброблених: так прогноз сам підлаштовується, якщо
        трапляються важкі профілі або сервер гальмує.
        """
        if self.status != 'running' or not self.total or self.processed < 2:
            return None
        spent = (timezone.now() - self.started).total_seconds()
        if spent <= 0:
            return None
        return int(spent / self.processed * (self.total - self.processed))

    @property
    def eta(self):
        left = self.seconds_left
        if left is None:
            return None
        return timezone.now() + timedelta(seconds=left)


class ScientistIssue(models.Model):
    """Позначка: з цим науковцем щось не так по конкретній базі.

    Ключ - трійка (науковець, база, вид). Той самий збій на тому самому
    науковці не плодить рядки, а піднімає лічильник і дату: інакше після
    десятка проходів список перетворився б на стрічку однакових записів.

    Стан веде людина: open - ще не дивились, checked - перевірено і
    виправлено, ignored - подивились і вирішили не чіпати (наприклад,
    профілю в базі справді немає і не буде).
    """
    KINDS = [
        ('no_profile', 'Ідентифікатор не працює'),
        ('no_answer', 'База не відповіла'),
        ('vanished', 'Значення зникло'),
        ('drop', 'Різке падіння'),
        ('manual', 'Позначено вручну'),
    ]
    STATES = [
        ('open', 'Потребує уваги'),
        ('checked', 'Перевірено'),
        ('ignored', 'Не чіпати'),
    ]

    id_issue = models.AutoField(primary_key=True)
    profile_id = models.CharField('Код науковця', max_length=8)
    source = models.CharField('База', max_length=10)
    kind = models.CharField('Вид', max_length=16, choices=KINDS)
    detail = models.TextField('Що саме', blank=True, default='')
    first_seen = models.DateTimeField('Вперше помічено', default=timezone.now)
    last_seen = models.DateTimeField('Востаннє', default=timezone.now)
    times = models.IntegerField('Повторів', default=1)
    state = models.CharField('Стан', max_length=10, choices=STATES, default='open')
    note = models.TextField('Примітка', blank=True, default='')
    changed_by = models.CharField('Хто розбирався', max_length=150, blank=True, default='')
    changed_at = models.DateTimeField('Коли розібрались', null=True, blank=True)

    class Meta:
        managed = False
        db_table = 'scientist_issue'
        verbose_name = 'Проблема з базою'
        verbose_name_plural = 'Проблеми з базами'
        ordering = ['-last_seen']

    def __str__(self):
        return '%s / %s: %s' % (self.profile_id, self.source, self.get_kind_display())

    @property
    def source_title(self):
        return {'scopus': 'Scopus', 'scholar': 'Google Scholar',
                'wos': 'Web of Science'}.get(self.source, self.source)


def note_issue(profile_id, source, kind, detail=''):
    """Ставить або оновлює позначку.

    Якщо людина вже позначила проблему перевіреною, а та повторилась -
    позначка знову стає відкритою: значить виправлення не допомогло або
    проблема повернулась, і про це треба знати.
    """
    if not profile_id:
        return None
    now = timezone.now()
    issue, created = ScientistIssue.objects.get_or_create(
        profile_id=profile_id, source=source, kind=kind,
        defaults={'detail': detail[:2000], 'first_seen': now, 'last_seen': now})
    if created:
        return issue
    issue.last_seen = now
    issue.times += 1
    issue.detail = detail[:2000] or issue.detail
    if issue.state == 'checked':
        issue.state = 'open'
    issue.save(update_fields=['last_seen', 'times', 'detail', 'state'])
    return issue


def clear_issue(profile_id, source, kind):
    """Прибирає позначку: проблема більше не відтворюється.

    Рядок видаляється, а не гаситься прапорцем - інакше таблиця росла б
    вічно, а користі з історії тут немає: важливо, що зараз не так.
    Позначки, які людина свідомо поставила в 'ignored', лишаємо.
    """
    ScientistIssue.objects.filter(
        profile_id=profile_id, source=source, kind=kind
    ).exclude(state='ignored').delete()


class UpdateJobError(models.Model):
    """Науковець, на якому оновлення спіткнулось, і чому саме."""
    id_error = models.AutoField(primary_key=True)
    job = models.ForeignKey('UpdateJob', on_delete=models.CASCADE, db_column='job_id',
                            related_name='error_list', verbose_name='Запуск')
    profile_id = models.CharField('Код', max_length=8, blank=True, default='')
    name = models.CharField('Науковець', max_length=250, blank=True, default='')
    reason = models.TextField('Причина', blank=True, default='')

    class Meta:
        managed = False
        db_table = 'update_job_error'
        verbose_name = 'Помилка оновлення'
        verbose_name_plural = 'Помилки оновлення'

    def __str__(self):
        return '%s: %s' % (self.name, self.reason[:60])


class BlockState(models.Model):
    """Коли база востаннє показала капчу - одна відмітка на всіх.

    Воркерів у gunicorn три, а оновлення взагалі окремий процес, тому
    тримати це в пам'яті не можна: кожен мав би свою думку. Рядок у базі
    бачать усі, і він переживає перезапуск контейнера.
    """
    source = models.CharField('Джерело', max_length=20, primary_key=True)
    noticed = models.DateTimeField('Помічено', default=timezone.now)
    note = models.TextField('Що саме', blank=True, default='')

    class Meta:
        managed = False
        db_table = 'block_state'
        verbose_name = 'Блокування джерела'
        verbose_name_plural = 'Блокування джерел'

    def __str__(self):
        return '%s: %s' % (self.source, self.noticed)
