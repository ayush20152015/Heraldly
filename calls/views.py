from django.core.paginator import Paginator
from django.http import Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import CallForm
from .models import Call
from .providers import PROVIDERS, get_provider
from .script import opening_line
from .services import LimitReached, apply_update, refresh_call, start_call
from .visitors import get_address_hash, get_visitor_id

# The timeline on the status page. The last step shows how the call ended.
STEPS = [
    ("Queued", Call.Status.QUEUED),
    ("Dialling", Call.Status.INITIATED),
    ("Ringing", Call.Status.RINGING),
    ("Speaking", Call.Status.IN_PROGRESS),
]


@never_cache
@require_http_methods(["GET", "POST"])
def home(request):
    visitor_id = get_visitor_id(request, create=True)
    form = CallForm(request.POST or None)
    status = 200
    if request.method == "POST":
        if form.is_valid():
            try:
                call = start_call(
                    visitor_id=visitor_id,
                    address_hash=get_address_hash(request),
                    **form.cleaned_data,
                )
            except LimitReached as exc:
                form.add_error(None, str(exc))
                status = 429
            else:
                return redirect("call-detail", call.pk)
        else:
            status = 422
    context = {"form": form, "opening_template": opening_line("{sender}")}
    return render(request, "calls/home.html", context, status=status)


@never_cache
@require_GET
def call_list(request):
    page = Paginator(Call.objects.filter(visitor_id=get_visitor_id(request)), 20).get_page(request.GET.get("page"))
    for call in page:
        refresh_call(call)
    return render(request, "calls/list.html", {"page": page})


def _status_context(request, pk):
    # Other people's calls look the same as calls that don't exist.
    call = refresh_call(get_object_or_404(Call, pk=pk, visitor_id=get_visitor_id(request)))
    rank = Call.STATUS_RANK[call.status]
    steps = []
    for label, step in STEPS:
        step_rank = Call.STATUS_RANK[step]
        if call.is_final:
            # Without an answer, nothing was spoken; a refused call was never dialled.
            done = call.status == Call.Status.COMPLETED or (
                step == Call.Status.QUEUED
                or (step != Call.Status.IN_PROGRESS and call.status in {"busy", "no-answer"})
            )
            state = "done" if done else "skipped"
        elif call.status == Call.Status.UNKNOWN:
            state = "done" if step == Call.Status.QUEUED else "todo"
        else:
            state = "done" if step_rank < rank else "current" if step_rank == rank else "todo"
        steps.append({"label": label, "state": state})
    return {"call": call, "steps": steps, "opening": opening_line(call.sender_name)}


@never_cache
@require_GET
def call_detail(request, pk):
    return render(request, "calls/detail.html", _status_context(request, pk))


@never_cache
@require_GET
def call_status(request, pk):
    """The live part of the status page, re-fetched by the browser."""
    return render(request, "calls/_status.html", _status_context(request, pk))


@csrf_exempt  # Authenticated by the provider's signature instead.
@require_POST
def provider_callback(request, provider, pk):
    if provider not in PROVIDERS:
        raise Http404
    update = get_provider(provider).parse_callback(request)
    if update is None:
        return HttpResponseForbidden("Invalid signature")
    call = get_object_or_404(Call, pk=pk, provider=provider)
    if not apply_update(call.pk, update):
        return HttpResponseForbidden("Call mismatch")
    return HttpResponse(status=204)


@csrf_exempt  # Fetched by the provider, which holds a signed, short-lived link.
@never_cache
@require_http_methods(["GET", "POST"])
def provider_script(request, provider, pk, token):
    if provider not in PROVIDERS:
        raise Http404
    call = get_object_or_404(Call, pk=pk, provider=provider)
    script = get_provider(provider).get_script(call, token)
    if script is None:
        raise Http404
    return HttpResponse(script, content_type="text/xml")
