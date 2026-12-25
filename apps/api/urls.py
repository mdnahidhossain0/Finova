from django.urls import path, re_path

from .views import account, assistant, auth, budgets, custody, money_requests, shopping, tasks, wallet

app_name = "api"

urlpatterns = [
    path("meta/", account.meta, name="meta"),
    path("countries/", account.countries, name="countries"),
    # Authentication and device sessions
    path("auth/login/", auth.login, name="login"),
    path("auth/register/", auth.register, name="register"),
    path("auth/refresh/", auth.refresh, name="refresh"),
    path("auth/logout/", auth.logout, name="logout"),
    path("auth/password-reset/", auth.password_reset, name="password_reset"),
    path("auth/verify-email/", auth.resend_verification, name="resend_verification"),
    path("auth/sessions/", auth.sessions, name="sessions"),
    path("auth/sessions/<uuid:session_id>/", auth.session_revoke, name="session_revoke"),
    # Account
    path("me/", account.me, name="me"),
    path("me/delete/", account.delete_account, name="delete_account"),
    path("kyc/", account.kyc, name="kyc"),
    path("activity/", account.activity, name="activity"),
    # Wallet and internal transfers
    path("wallet/", wallet.overview, name="wallet"),
    path("wallet/ledger/", wallet.ledger, name="ledger"),
    path("transfers/", wallet.transfers, name="transfers"),
    path("transfers/preview/", wallet.transfer_preview, name="transfer_preview"),
    path("transfers/confirm/", wallet.transfer_confirm, name="transfer_confirm"),
    path("transfers/<uuid:transfer_id>/", wallet.transfer_detail, name="transfer_detail"),
    # Money requests
    path("money-requests/", money_requests.collection, name="money_requests"),
    path("money-requests/<uuid:request_id>/", money_requests.detail, name="money_request"),
    path("money-requests/<uuid:request_id>/accept/", money_requests.accept, name="money_request_accept"),
    path("money-requests/<uuid:request_id>/decline/", money_requests.decline, name="money_request_decline"),
    path("money-requests/<uuid:request_id>/cancel/", money_requests.cancel, name="money_request_cancel"),
    # USDT custody (TON, Polygon via Fireblocks)
    path("custody/", custody.overview, name="custody"),
    path("custody/deposit-address/", custody.deposit_address, name="deposit_address"),
    path("custody/deposits/", custody.deposits, name="deposits"),
    path("custody/withdrawals/", custody.withdrawals, name="withdrawals"),
    path("custody/withdrawals/preview/", custody.withdrawal_preview, name="withdrawal_preview"),
    path("custody/withdrawals/confirm/", custody.withdrawal_confirm, name="withdrawal_confirm"),
    path("custody/withdrawals/<uuid:withdrawal_id>/", custody.withdrawal_detail, name="withdrawal_detail"),
    # AI assistant
    path("assistant/conversations/", assistant.conversations, name="conversations"),
    path("assistant/conversations/<uuid:conversation_id>/", assistant.conversation, name="conversation"),
    path("assistant/conversations/<uuid:conversation_id>/messages/", assistant.send_message, name="send_message"),
    path("assistant/conversations/<uuid:conversation_id>/messages/<int:message_id>/", assistant.delete_message, name="delete_message"),
    path("assistant/conversations/<uuid:conversation_id>/research/", assistant.research, name="research"),
    path("assistant/conversations/<uuid:conversation_id>/save-budget/", assistant.save_budget, name="save_budget"),
    path("assistant/conversations/<uuid:conversation_id>/save-plan/", assistant.save_plan, name="save_plan"),
    path("assistant/sources/<uuid:source_id>/fetch/", assistant.fetch_source, name="fetch_source"),
    path("assistant/apps/", assistant.partner_apps, name="partner_apps"),
    path("assistant/apps/<slug:slug>/", assistant.partner_app, name="partner_app"),
    # Budgets and plans
    path("budgets/", budgets.budgets, name="budgets"),
    path("budgets/<uuid:estimate_id>/", budgets.budget, name="budget"),
    path("plans/", budgets.plans, name="plans"),
    path("plans/<uuid:plan_id>/", budgets.plan, name="plan"),
    # Shopping
    path("shopping/search/", shopping.search, name="shopping_search"),
    path("shopping/items/<int:item_id>/proposal/", shopping.propose, name="shopping_propose"),
    path("shopping/proposals/", shopping.proposals, name="shopping_proposals"),
    path("shopping/proposals/<uuid:proposal_id>/", shopping.proposal, name="shopping_proposal"),
    path("shopping/proposals/<uuid:proposal_id>/approve/", shopping.approve, name="shopping_approve"),
    # Tasks (AgentGuard)
    path("tasks/", tasks.tasks, name="tasks"),
    path("tasks/<uuid:task_id>/", tasks.task, name="task"),
    path("tasks/<uuid:task_id>/submit/", tasks.submit, name="task_submit"),
    path("tasks/<uuid:task_id>/verify/", tasks.verify, name="task_verify"),
    path("tasks/<uuid:task_id>/fund/", tasks.fund, name="task_fund"),
    path("tasks/<uuid:task_id>/release/", tasks.release, name="task_release"),
    path("tasks/<uuid:task_id>/dispute/", tasks.dispute, name="task_dispute"),
    re_path(r"^.*$", account.not_found),
]
