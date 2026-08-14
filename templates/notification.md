# {{title}}

Dear {{name}},

{{message}}

{% if action_url|default(false) %}
[{{action_text}}]({{action_url}})
{% endif %}

---

*Sent by BOB Mailer*
