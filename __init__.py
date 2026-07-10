from ._anvil_designer import ReportsTemplate
from anvil import *
import anvil.server
import anvil.media


class Reports(ReportsTemplate):
    def __init__(self, **properties):
        self.init_components(**properties)
        self.dd_org.items = ["(All organizers)"] + anvil.server.call('list_organizer_names')
        self.dd_org.selected_value = "(All organizers)"
        self.dd_period.items = ["(All periods)"] + anvil.server.call('list_periods')
        self.dd_period.selected_value = "(All periods)"
        self._load()

    def _filters(self):
        org = self.dd_org.selected_value
        per = self.dd_period.selected_value
        org = None if org in (None, "(All organizers)") else org
        per = None if per in (None, "(All periods)") else per
        return org, per

    def _load(self):
        org, per = self._filters()
        rows = anvil.server.call('get_report_rows', org, per)
        self.list_panel.clear()
        total = 0
        for r in rows:
            total += r['commission']
            self.list_panel.add_component(self._report_card(r))
        self.total_label.text = "{} invoice(s)   -   commission total THB {:,.0f}".format(len(rows), total)

    def _report_card(self, r):
        colour = {'Paid': '#1a7f4b', 'Due': '#c2620a', 'Overdue': '#b3372f'}.get(r['status'])
        card = ColumnPanel(role='card', spacing_above='small', spacing_below='small')
        card.add_component(Label(
            text="{}  -  {}  -  GMV THB {:,.0f}  -  commission THB {:,.0f}".format(
                r['organizer_name'], r['period'], r['gmv'], r['commission']),
            bold=True))
        card.add_component(Label(text="{}  -  issued {}".format(r['status'], r['issued_str']),
                                 foreground=colour))
        return card

    def apply_click(self, **event_args):
        self._load()

    def export_click(self, **event_args):
        org, per = self._filters()
        media = anvil.server.call('export_report_csv', org, per)
        anvil.media.download(media)

    def link_dashboard_click(self, **event_args):
        open_form('Dashboard')

    def link_orgs_click(self, **event_args):
        open_form('Organizers')

    def link_events_click(self, **event_args):
        open_form('Events')

    def link_reports_click(self, **event_args):
        pass
