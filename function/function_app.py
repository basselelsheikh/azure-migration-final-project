import datetime
import os
import azure.functions as func
import logging
import psycopg2
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail, Email, To, Content

app = func.FunctionApp()

def send_email_sendgrid(recipient_name: str, recipient_email: str, subject: str, body: str) -> bool:
    
    api_key = os.environ.get('SENDGRID_API_KEY')
    sender_email = os.environ.get('SENDER_EMAIL')
    
    message = Mail(
        from_email=sender_email,
        to_emails=recipient_email,
        subject=subject,
        html_content=body
    )
    
    sg = SendGridAPIClient(api_key)
    response = sg.send(message)
    
    if response.status_code >= 200 and response.status_code < 300:
        return True
    else:
        return False
    
@app.service_bus_queue_trigger(arg_name="azservicebus", queue_name="notificationqueue",
                               connection="course4sb2811_SERVICEBUS") 
def servicebus_queue_trigger(azservicebus: func.ServiceBusMessage):
    logging.info('Python ServiceBus Queue trigger processed a message: %s',
                azservicebus.get_body().decode('utf-8'))
    
    host = os.environ['PG_HOST']
    dbname = os.environ['PG_DBNAME']
    user = os.environ['PG_USER']
    password = os.environ['PG_PASSWORD']

    notification_id = int(azservicebus.get_body().decode('utf-8'))

    with psycopg2.connect(
            host=host, dbname=dbname, user=user, password=password,
            sslmode='require', connect_timeout=10
        ) as conn:
            
            with conn.cursor() as cur:
                
                sql_notification = """
                    SELECT subject, message 
                    FROM notification 
                    WHERE id = %s;
                """
                cur.execute(sql_notification, (notification_id,))
                
                result = cur.fetchone()

                notification_data = {
                    "subject": result[0],
                    "message": result[1],
                }
                
                sql_attendees = """
                    SELECT first_name, last_name, email 
                    FROM attendee;
                """
                cur.execute(sql_attendees)
                
                attendees_result = cur.fetchall()
                
                attendees = [
                    {
                        "name": f"{row[0]} {row[1]}",
                        "email": row[2]
                    } 
                    for row in attendees_result
                ]

            base_subject = notification_data['subject']
            body = notification_data['message']

            notified_count = 0

            for attendee in attendees:
                personalized_subject = f"[{base_subject}] - Hello, {attendee['name']}!"
                
                if send_email_sendgrid(attendee['name'], attendee['email'], personalized_subject, body):
                    notified_count += 1
            
            new_status = f"Notified {notified_count} attendees"
            completed_time = datetime.datetime.now(datetime.timezone.utc)

            with conn.cursor() as cur_update:
                sql_update = """
                    UPDATE notification
                    SET completed_date = %s, 
                        status = %s
                    WHERE id = %s;
                """
                cur_update.execute(sql_update, (completed_time, new_status, notification_id))
            
            conn.commit()