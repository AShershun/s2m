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
    rank = models.ForeignKey('Rank', on_delete=models.CASCADE, db_column='rank', to_field='id_rank', blank=True,
                             verbose_name="Наукове звання")
    degree = models.ForeignKey('Degree', on_delete=models.CASCADE, db_column='degree', to_field='id_degree', blank=True, null=True,
                               verbose_name="Наукова ступінь")
    post = models.ForeignKey('Post', on_delete=models.CASCADE, db_column='post', to_field='id_post', blank=True, null=True,
                             verbose_name="Посада")
    speciality = models.ManyToManyField('Speciality', blank=True, verbose_name="Спеціальність")
    work_state = models.ForeignKey('WorkState', on_delete=models.CASCADE, db_column='work_state', to_field='id_state',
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
    )
    STATUSES = (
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

    class Meta:
        managed = False
        db_table = 'update_job'
        ordering = ('-started',)
        verbose_name = 'Оновлення наукометрії'
        verbose_name_plural = 'Оновлення наукометрії'

    def __str__(self):
        return '%s %s (%s)' % (self.get_source_display(), self.started, self.status)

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
