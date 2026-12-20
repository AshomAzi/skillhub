from django.shortcuts import render

from dashboard.models import Service

def home(request):
    services = Service.objects.filter(
        visibility=Service.Visibility.ACTIVE
    ).prefetch_related("images")
    return render(request, "index.html", {"services": services})