from django.contrib import admin
from django.utils.html import format_html
from .models import Degree, Department, Faculty, Institute, Post, Rank, Scientist, Speciality, WorkState, \
    PublicationScopus, PublicationWos, Keyword, ScientistIssue


class IssueFilter(admin.SimpleListFilter):
    """Відбір науковців, у яких оновлення на щось наштовхнулось.

    Окремим пунктом винесено «ідентифікатор не працює»: це єдиний вид,
    який лагодиться прямо тут, у полі з ID, і саме за ним сюди приходять.
    """
    title = u'Проблеми з базами'
    parameter_name = 'issue'

    def lookups(self, request, model_admin):
        return (
            ('any', u'Є позначка'),
            ('no_profile', u'Ідентифікатор не працює'),
            ('scholar', u'Google Scholar'),
            ('wos', u'Web of Science'),
            ('scopus', u'Scopus'),
            ('none', u'Без позначок'),
        )

    def queryset(self, request, queryset):
        value = self.value()
        if not value:
            return queryset
        rows = ScientistIssue.objects.filter(state='open')
        if value in ('scholar', 'wos', 'scopus'):
            rows = rows.filter(source=value)
        elif value == 'no_profile':
            rows = rows.filter(kind='no_profile')
        codes = set(rows.values_list('profile_id', flat=True))
        if value == 'none':
            return queryset.exclude(profile_id__in=codes)
        return queryset.filter(profile_id__in=codes)


@admin.register(Institute)
class InstituteAdmin(admin.ModelAdmin):
    list_display = ("title_institute", "abbreviation")


@admin.register(Faculty)
class FacultyAdmin(admin.ModelAdmin):
    list_display = ("title_faculty", "abbreviation")
    list_filter = ("institute",)

    def get_queryset(self, request):
        queryset = super(FacultyAdmin, self).get_queryset(request)
        queryset = queryset.order_by('title_faculty')
        return queryset


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("title_department", "abbreviation")
    list_filter = ("faculty__institute",)

    def get_queryset(self, request):
        queryset = super(DepartmentAdmin, self).get_queryset(request)
        queryset = queryset.order_by('title_department')
        return queryset


@admin.register(Degree)
class DegreeAdmin(admin.ModelAdmin):
    list_display = ("title_degree",)


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("title_post",)


@admin.register(Rank)
class RankAdmin(admin.ModelAdmin):
    list_display = ("title_rank",)


@admin.register(Speciality)
class SpecialityAdmin(admin.ModelAdmin):
    list_display = ("speciality_title", "speciality_code", )
    search_fields = ("speciality_title",)


@admin.register(Keyword)
class KeywordAdmin(admin.ModelAdmin):
    list_display = ("keyword_title",)

# class KeywordInline(admin.TabularInline):
#     model = Keyword
#     extra = 1

@admin.register(WorkState)
class WorkStateAdmin(admin.ModelAdmin):
    list_display = ("title_work_state",)


@admin.register(PublicationScopus)
class PublicationScopusAdmin(admin.ModelAdmin):
    list_display = ("publication_title",)


@admin.register(PublicationWos)
class PublicationWosAdmin(admin.ModelAdmin):
    list_display = ("publication_title",)


@admin.register(Scientist)
class ScientistAdmin(admin.ModelAdmin):
    list_display = ("name", "issues", "orcid", "profile_id", "staff", "draft",
                    "date_update")
    list_display_links = ("name",)
    list_filter = (IssueFilter, "department__faculty__institute", "draft", "staff")
    search_fields = ("profile_id", "lastname_uk", "lastname_en",
                     "email",)  # "post__title_post", "degree__title_degree", "rank__title_rank", "speciality__speciality_title", "speciality__speciality_code", "work_state__title_work_state"
    readonly_fields = ("profile_id",)
    save_on_top = True
    list_editable = ("staff", "draft")
    list_per_page = 100
    fieldsets = (
        ("Основна інформація", {
            "fields": ("lastname_uk", "firstname_uk", "middlename_uk", "lastname_en", "firstname_en", "email")
        }),
        (None, {
            "fields": ("department", "post", "rank", "degree", "speciality", "work_state")
        }),
        ("Наукометричні показники", {
            "fields": ("orcid", ("google_scholar", "h_index_google_scholar", "google_scholar_count_pub"),
                       ("scopusid", "h_index_scopus", "scopus_count_pub"),
                       ("publons", "h_index_publons", "publons_count_pub"))
            
        }),
        (None, {
            "fields": ("publication_wos", "publication_scopus")
        }),
        (None, {
            "fields": ("profile_id", "staff", "draft")
        }),
    )

    def name(self, obj):
        return "%s %s %s" % (obj.lastname_uk, obj.firstname_uk, obj.middlename_uk)

    name.short_description = "ПІБ"

    def get_queryset(self, request):
        return super(ScientistAdmin, self).get_queryset(request) \
                                          .order_by('lastname_uk')

    def issues(self, obj):
        """Що саме не так - одним поглядом, без відкривання картки.

        Запит на кожен рядок тут припустимий: сторінка показує сто осіб,
        а таблиця позначок маленька й індексована по profile_id.
        """
        rows = ScientistIssue.objects.filter(profile_id=obj.profile_id,
                                             state='open')
        if not rows:
            return ''
        short = {'scholar': 'GS', 'wos': 'WoS', 'scopus': 'Scopus'}
        parts = [u'%s: %s' % (short.get(r.source, r.source),
                              r.get_kind_display().lower()) for r in rows]
        return format_html(
            u'<span style="color:#c05600;font-weight:600">{}</span>',
            u'; '.join(parts))

    issues.short_description = u'Проблеми'


@admin.register(ScientistIssue)
class ScientistIssueAdmin(admin.ModelAdmin):
    """Окремий розділ: усі позначки списком, із фільтрами.

    Редагувати тут можна тільки те, що вирішує людина - стан і примітку.
    Решту пише оновлення, і правка руками лише заплутала б картину.
    """
    list_display = ('profile_id', 'who', 'source', 'kind', 'state', 'times',
                    'last_seen', 'note')
    list_filter = ('state', 'source', 'kind')
    search_fields = ('profile_id', 'detail', 'note')
    list_editable = ('state', 'note')
    readonly_fields = ('profile_id', 'source', 'kind', 'detail', 'first_seen',
                       'last_seen', 'times', 'changed_by', 'changed_at')
    list_per_page = 60

    def has_add_permission(self, request):
        return False

    def who(self, obj):
        person = Scientist.objects.filter(profile_id=obj.profile_id).first()
        if person is None:
            return u'—'
        return u'%s %s' % (person.lastname_uk, person.firstname_uk)

    who.short_description = u'Науковець'


admin.site.site_title = "S2M"
admin.site.site_header = "S2M Адміністрування"
