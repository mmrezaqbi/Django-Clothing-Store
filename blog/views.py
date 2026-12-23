from datetime import timedelta

from django.core.paginator import Paginator
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.translation import get_language, gettext as _
from django.views.decorators.http import require_GET

from dashboard.models import AboutPage, ContactMessage, ContactPage, FaqPage, PrivacyPage, ReturnPage, SitePage, SupportPage, TermsPage
from accounts.throttle import client_ip
from shop.currency import get_currency

from .forms import ContactForm
from .homepage import build_home, catalog_cards
from .models import Article, ArticleCategory
from .search import KINDS, MIN_CHARS, SORTS, _page_links, normalize_query, results_context, suggest

ARTICLES_PER_PAGE = 9
RELATED_ARTICLES = 3
CONTACT_PER_HOUR = 5       # messages one visitor (IP address) may send


def homePage(request):
    return render(request, 'index.html', build_home(get_currency(request)))


def about_page(request):
    """templates/about.html: texts, features, stats and testimonials all come from the panel (AboutPage)."""
    about = AboutPage.load()
    return render(request, "about.html", {
        "about": about,
        "features": list(about.features.filter(is_active=True)) if about.show_features else [],
        "stats": list(about.stats.filter(is_active=True)) if about.show_stats else [],
        "testimonials": list(about.testimonials.filter(is_active=True)) if about.show_testimonials else [],
    })


def support_page(request):
    """templates/support.html: everything on the page comes from the panel (SupportPage)."""
    support = SupportPage.load()

    def rows(manager, visible, required):
        # a row added in the panel but left without its main text is not shown
        return [row for row in manager.filter(is_active=True) if getattr(row, required)] if visible else []

    return render(request, "support.html", {
        "support": support,
        "topics": rows(support.topics, support.show_topics, "title"),
        "resources": rows(support.resources, support.show_resources, "title"),
        "faqs": rows(support.faqs, support.show_faqs, "question"),
    })


def return_policy_page(request):
    """templates/return-policy.html: everything on the page comes from the panel (ReturnPage)."""
    returns = ReturnPage.load()

    def rows(manager, visible, required="title"):
        return [row for row in manager.filter(is_active=True) if getattr(row, required)] if visible else []

    return render(request, "return-policy.html", {
        "returns": returns,
        "cards": rows(returns.cards, returns.show_cards),
        "requirements": rows(returns.requirements, returns.show_requirements),
        "exceptions": rows(returns.exceptions, returns.show_exceptions),
        "steps": rows(returns.steps, returns.show_steps),
        "faqs": rows(returns.faqs, returns.show_faqs, "question"),
    })


def terms_page(request):
    """templates/tos.html: the sections come from the panel (TermsPage)."""
    terms = TermsPage.load()
    return render(request, "tos.html", {
        "terms": terms,
        "sections": [s for s in terms.sections.filter(is_active=True) if s.title],
    })


def privacy_page(request):
    """templates/privacy.html: everything on the page comes from the panel (PrivacyPage)."""
    privacy = PrivacyPage.load()

    def rows(manager, visible):
        return [row for row in manager.filter(is_active=True) if row.title] if visible else []

    return render(request, "privacy.html", {
        "privacy": privacy,
        "badges": rows(privacy.badges, privacy.show_badges),
        "cards": rows(privacy.cards, privacy.show_cards),
        "measures": rows(privacy.measures, privacy.show_measures),
        "rights": rows(privacy.rights, privacy.show_rights),
        "notes": rows(privacy.notes, privacy.show_notes),
    })


def faq_page(request):
    """templates/faq.html: questions and side card come from the panel (FaqPage)."""
    faq = FaqPage.load()
    return render(request, "faq.html", {
        "faq": faq,
        "questions": [q for q in faq.questions.filter(is_active=True) if q.question],
    })


def contact_page(request):
    """templates/contact.html. Messages of the form are read in the panel (محتوا › پیام‌های تماس)."""
    contact = ContactPage.load()
    form = ContactForm()
    if request.method == "POST" and contact.show_form:
        form = ContactForm(request.POST)
        ip = client_ip(request)
        key = salted_hmac("contact-form", ip, algorithm="sha256").hexdigest() if ip else ""
        recent = ContactMessage.objects.filter(created_at__gte=timezone.now() - timedelta(hours=1))
        if form.is_valid():
            if form.cleaned_data["website"]:
                return redirect("contact")          # a bot: nothing is stored, and it is not told so
            if key and recent.filter(sender_key=key).count() >= CONTACT_PER_HOUR:
                form.add_error(None, _("You have sent several messages. Please try again later."))
            else:
                message = form.save(commit=False)
                message.sender_key, message.language = key, (get_language() or "")[:5]
                message.save()
                request.session["contact_sent"] = True
                return redirect("contact")
    sent = request.method == "GET" and request.session.pop("contact_sent", False)
    return render(request, "contact.html", {"contact": contact, "form": form, "sent": sent})


def site_page(request, slug):
    """templates/page.html: a page created in the panel (محتوا › برگه‌های سایت). Unpublished pages are staff-only."""
    page = get_object_or_404(SitePage, slug=slug)
    user = request.user
    if not page.is_active and not (user.is_authenticated and user.is_staff):
        raise Http404
    return render(request, "page.html", {"page": page})


def article_list(request):
    """templates/articles.html: published articles, newest first, optionally of one category (?category=<slug>)."""
    published = Article.objects.published()
    categories = list(ArticleCategory.objects.filter(is_active=True))
    category = next((c for c in categories if c.slug == request.GET.get("category")), None)
    articles = category.all_articles() if category else published
    page = Paginator(articles.order_by("-published_at", "-pk"), ARTICLES_PER_PAGE).get_page(request.GET.get("page"))
    # only categories that lead somewhere (their own or a subcategory's published articles)
    chips = [c for c in categories if c.all_articles().exists()]
    return render(request, "articles.html", {
        "canonical_query": f"page={page.number}" if page.number > 1 else "",
        "page_obj": page, "pages": _page_links(page) if page.paginator.num_pages > 1 else [],
        "categories": chips, "category": category,
    })


def article_detail(request, slug):
    """templates/article.html. Drafts and scheduled articles are visible to staff only."""
    user = request.user
    qs = Article.objects.all() if (user.is_authenticated and user.is_staff) else Article.objects.published()
    article = get_object_or_404(qs.prefetch_related("images", "related_products", "categories"), slug=slug)
    similar = (Article.objects.published().filter(categories__in=article.categories.all())
               .exclude(pk=article.pk).distinct().order_by("-published_at", "-pk")[:RELATED_ARTICLES])
    related = catalog_cards([p.pk for p in article.related_products.all()], get_currency(request))
    return render(request, "article.html", {"article": article, "related_cards": related, "similar_articles": similar})


@require_GET
def search_suggest(request):
    """JSON for the live search box in the header."""
    query = normalize_query(request.GET.get("q"))
    if len(query) < MIN_CHARS:
        return JsonResponse({"query": query, "products": [], "articles": [], "all_url": ""})
    return JsonResponse(suggest(query, get_currency(request)))


@require_GET
def search_results(request):
    """templates/search-results.html"""
    query = normalize_query(request.GET.get("q"))
    kind = request.GET.get("type")
    sort = request.GET.get("sort")
    ctx = results_context(
        query,
        kind if kind in KINDS else "all",
        sort if sort in SORTS else "relevance",
        request.GET.get("page"),
        get_currency(request),
    )
    return render(request, "search-results.html", ctx)
