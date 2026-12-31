import logging

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.vary import vary_on_headers

from .retrieval import retrieve_photos

logger = logging.getLogger(__name__)


@login_required
@vary_on_headers("HX-Request")
def index(request):
    search_query = request.GET.get("q", "").strip()
    if not search_query:
        return redirect("photos:library")

    context = {"search_query": search_query}
    try:
        context["photos"] = list(retrieve_photos(request.user, search_query))
    except Exception:
        logger.exception("Photo search failed")
        context["search_failed"] = True

    is_partial = request.htmx and not request.htmx.history_restore_request
    return render(request, "search/_results.html" if is_partial else "search/search.html", context)
