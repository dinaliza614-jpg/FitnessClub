# Приёмочные сценарии: учётные записи, доступ и уведомления

Сценарии автоматизированы в pytest. Команда запуска из корня проекта: `python -m pytest -v`.

| № | Сценарий | Ожидаемый результат | Автоматическая проверка |
|---:|---|---|---|
| 1 | Вход с корректными учётными данными | Пользователь входит и попадает на разрешённую страницу | `test_demo_credentials_authenticate_and_roles_reach_expected_pages` |
| 2 | Вход с неверным логином или паролем | Вход отклонён, показано общее сообщение об ошибке | `test_invalid_login_credentials_are_rejected` |
| 3 | Вход заблокированного пользователя | Авторизация не выполняется | `test_disabled_employee_cannot_login` |
| 4 | Регистрация с коротким паролем | Создание аккаунта отклоняется | `test_registration_rejects_short_password_and_duplicate_username` |
| 5 | Регистрация с уже занятым логином | Дубликат логина отклоняется | `test_registration_rejects_short_password_and_duplicate_username` |
| 6 | Создание аккаунта администратором | Аккаунт создаётся с выбранной ролью и связью с предметной сущностью | `test_admin_can_create_account_with_client_or_trainer_link` |
| 7 | Изменение логина на занятый | Изменение отклоняется | `test_profile_rejects_duplicate_username` |
| 8 | Смена пароля с неверным текущим паролем | Пароль не изменяется | `test_profile_requires_correct_current_password` |
| 9 | Успешная смена пароля | В БД хранится хеш, новый пароль проходит проверку | `test_profile_updates_username_and_hashes_new_password` |
| 10 | Несовпадающее подтверждение нового пароля | Изменение отклоняется | `test_profile_rejects_mismatched_new_password` |
| 11 | Попытка администратора управлять ролями | Операция запрещена: это полномочие главного администратора | `test_admin_is_denied_staff_management_and_unknown_future_endpoints` |
| 12 | Попытка тренера открыть клиентскую базу | Сервер возвращает 403 | `test_trainer_can_open_attendance_but_cannot_manage_clients` |
| 13 | Попытка посетителя изменить расписание | Сервер возвращает 403 | `test_admin_cannot_manage_staff_and_visitor_cannot_post_schedule` |
| 14 | Попытка тренера создать занятие или отменить чужую запись | Сервер возвращает 403 | `test_trainer_cannot_create_training_or_cancel_booking` |
| 15 | Попытка тренера отметить чужую посещаемость | Сервер возвращает 403 | `test_trainer_cannot_mark_another_trainers_booking` |
| 16 | Посетитель открывает личные записи | Отображаются только бронирования связанного клиента | `test_visitor_sees_only_own_bookings` |
| 17 | Тренер открывает расписание | Отображаются только занятия связанного тренера | `test_trainer_sees_only_assigned_training` |
| 18 | Посетитель пытается открыть общий экспорт и админские записи | Сервер возвращает 403 | `test_trainer_and_visitor_cannot_export_or_read_global_analytics` |
| 19 | Изменение роли пользователя | Роль меняется, пользователю создаётся личное уведомление | `test_role_change_creates_private_notification` |
| 20 | Блокировка аккаунта | Статус меняется, уведомление сохраняется, вход запрещён | `test_blocking_account_creates_notification_and_prevents_login` |
| 21 | Попытка пользователя отключить собственную учётную запись | Операция отклоняется | `test_main_admin_cannot_disable_or_demote_own_account` |
| 22 | Защита последнего активного главного администратора | После блокировки другого администратора остаётся активный главный администратор; он не может отключить/понизить себя | `test_admin_protection_never_leaves_zero_active_main_admins` |
| 23 | Создание записи на тренировку | Уведомления создаются связанному посетителю и тренеру | `test_booking_creation_notifies_linked_visitor_and_trainer` |
| 24 | Назначение тренировки | Связанному тренеру создаётся уведомление | `test_training_creation_notifies_linked_trainer` |
| 25 | Отмена бронирования | Посетителю создаётся уведомление об отмене | `test_booking_cancellation_notifies_linked_visitor` |
| 26 | Просмотр уведомлений и отметка прочитанного | Пользователь видит только свои уведомления; непрочитанные можно отметить все сразу | `test_notifications_are_private_and_mark_all_read` |
| 27 | Перезапуск приложения | Ранее созданное уведомление остаётся в постоянной БД | `test_notifications_survive_new_app_instance` |
| 28 | Выход из учётной записи | Выход фиксируется в журнале действий | `test_logout_is_saved_in_user_activity_log` |
| 29 | Просмотр журнала другого пользователя обычным администратором | Доступ запрещён | `test_user_activity_page_is_restricted_to_main_admin` |

Дополнительно тесты проверяют регистрацию, фильтры и статистику панели пользователей, повторную активацию бронирования, экспорт CSV/XLSX и постоянство журнала действий. Полный фактический результат последнего CI запуска фиксируется в `TEST_REPORT.md`.

| 30 | Выход из учётной записи | Сессия завершается, пользователь возвращается на страницу входа | `test_logout_is_saved_in_user_activity_log` |
