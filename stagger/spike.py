"""TEMPORARY upload check for the deploy spike. Delete this file afterwards.

It answers one question on the live host: can a browser upload an image
that ends up in Vercel Blob? The page saves one image through Django's
default storage (settings.STORAGES["default"]) and shows the URL it gets.

The page exists only while the environment variable SPIKE_UPLOAD_ENABLED is
"True"; otherwise it answers 404, as if it were not there. Anyone who knows
the address can upload while it is on, so switch it off right after the check.

To remove it: delete this file, its test (stagger/tests/test_spike.py), its
line in stagger/urls.py and SPIKE_UPLOAD_ENABLED in stagger/settings.py.
"""

from django import forms
from django.conf import settings
from django.core.files.storage import default_storage
from django.http import Http404, HttpResponse
from django.template import engines

# The host refuses requests above 4.5 MB. 4 MB leaves room for the rest of
# the request (form fields, headers, the multipart wrapping around the file).
MAX_UPLOAD_BYTES = 4 * 1024 * 1024

# A tiny page kept here, not in templates/, so the whole spike is one file.
# {% csrf_token %} adds the hidden field Django's CSRF check looks for.
# enctype="multipart/form-data" is required for a form that sends a file.
PAGE = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Upload check (temporary)</title></head>
<body>
  <h1>Upload check (temporary)</h1>
  {% if url %}
    <p>Saved. URL: <a href="{{ url }}">{{ url }}</a></p>
    <img src="{{ url }}" alt="The uploaded image" width="200">
  {% endif %}
  <form method="post" enctype="multipart/form-data">
    {% csrf_token %}
    {{ form.as_p }}
    <button type="submit">Upload</button>
  </form>
</body>
</html>"""


class UploadForm(forms.Form):
    """One image. ImageField uses Pillow to check the file really is one."""

    image = forms.ImageField()

    def clean_image(self):
        """Reject files over the size limit before anything is stored."""
        image = self.cleaned_data["image"]
        if image.size > MAX_UPLOAD_BYTES:
            raise forms.ValidationError("The file is too large (limit: 4 MB).")
        return image


def upload_check(request):
    """Show the form; on a valid POST save the image and show its URL."""
    if not settings.SPIKE_UPLOAD_ENABLED:
        raise Http404

    url = None
    # request.FILES holds the uploaded file; request.POST the other fields.
    form = UploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        image = form.cleaned_data["image"]
        # save() returns the name the storage chose; url() turns it into an
        # address a browser can open (for Blob storage both are the URL).
        stored_name = default_storage.save(f"spike/{image.name}", image)
        url = default_storage.url(stored_name)

    # Turn the PAGE text into a template and fill it in. Passing request
    # lets the template engine produce the {% csrf_token %} field.
    template = engines["django"].from_string(PAGE)
    return HttpResponse(template.render({"form": form, "url": url}, request))
