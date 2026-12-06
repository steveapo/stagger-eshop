"""Template filters that give Django's form fields Bootstrap's classes.

Django prints a field's input without any class, and a template cannot
add one. These two filters do it, for _form_fields.html:

    {{ field|bs_label }}   the <label> with class="form-label"
    {{ field|bs_widget }}  the input with class="form-control" (or
                           "form-select" for a menu), plus "is-invalid"
                           when the field has errors

They call Django's own label_tag() and as_widget(), so everything Django
adds stays: the label's colon, required, aria-invalid="true" on a wrong
field and aria-describedby pointing at its help text and errors.
"""

from django import forms
from django import template

register = template.Library()

# Inputs that keep the look the browser gives them (site.css), so they get
# no Bootstrap class: tick boxes, round buttons, file pickers, hidden fields.
PLAIN_WIDGETS = (
    forms.CheckboxInput,
    forms.RadioSelect,
    forms.CheckboxSelectMultiple,
    forms.FileInput,
    forms.HiddenInput,
)


def widget_class(field):
    """The Bootstrap class for this field's input, or "" for none."""
    widget = field.field.widget
    if isinstance(widget, PLAIN_WIDGETS):
        return ""
    if isinstance(widget, forms.Select):
        return "form-select"
    return "form-control"


@register.filter
def bs_label(field):
    """The field's <label>, with Bootstrap's form-label class."""
    return field.label_tag(attrs={"class": "form-label"})


@register.filter
def bs_widget(field):
    """The field's input, with Bootstrap's class added to its own ones."""
    classes = [field.field.widget.attrs.get("class", ""), widget_class(field)]
    if field.errors:
        classes.append("is-invalid")
    joined = " ".join(c for c in classes if c)
    if not joined:
        return field.as_widget()
    return field.as_widget(attrs={"class": joined})
