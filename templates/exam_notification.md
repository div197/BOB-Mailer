# 📢 Exam Notification: {{exam_name}}

Dear {{student_name}},

## {{notification_type}}

**Exam:** {{exam_name}}
{% if important_date|default(false) %}
**Important Date:** {{important_date}}
{% endif %}

### Details

{{details}}

### Action Required

{{action_required}}

### Learn More

[View Full Notification]({{notification_url}})

---

*Stay updated with ABC Steps*

**Unsubscribe:** {{unsubscribe_url}}
