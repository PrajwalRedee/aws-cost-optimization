import boto3
import os
import time
import json

AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
SNS_TOPIC_ARN = os.getenv("SNS_TOPIC_ARN")
ALERT_EMAIL = os.getenv("ALERT_EMAIL")

sns = boto3.client("sns", region_name=AWS_REGION)

def ensure_subscription():
    """Ensure the alert email is subscribed to the SNS topic"""
    print(f"Checking subscription for {ALERT_EMAIL}...")
    subs = sns.list_subscriptions_by_topic(TopicArn=SNS_TOPIC_ARN)["Subscriptions"]
    
    for sub in subs:
        if sub["Protocol"] == "email" and sub["Endpoint"] == ALERT_EMAIL:
            if sub["SubscriptionArn"] != "PendingConfirmation":
                print(f"Already subscribed: {sub['SubscriptionArn']}")
                return True
            else:
                print("Subscription pending confirmation. Please check your email and confirm.")
                return False
    
    print("Subscribing new email endpoint...")
    sns.subscribe(
        TopicArn=SNS_TOPIC_ARN,
        Protocol="email",
        Endpoint=ALERT_EMAIL
    )
    print("Subscription request sent. Check your email inbox and click 'Confirm subscription'.")
    return False


def send_test_alert():
    """Send a test alert message"""
    print("📤 Sending test SNS alert...")
    response = sns.publish(
        TopicArn=SNS_TOPIC_ARN,
        Subject="CloudWise Test Alert",
        Message="CloudWise SNS alert system is working successfully!"
    )
    print("Alert sent successfully.")
    print(json.dumps(response, indent=2))


if __name__ == "__main__":
    if ensure_subscription():
        send_test_alert()
    else:
        print("\nPlease confirm the subscription in your email first, then re-run this script.")
