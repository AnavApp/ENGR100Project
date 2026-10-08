# This script takes in 2 numbers, sends them to the user's ESP32, and prints the result.
# Make sure that the ESP32 is running and flashed prior to running this script.
# Also make sure that your computer is connected to the router's WiFi access point prior to running this script.
import socket
import time

TCP_IP = "192.168.50.227" # Set the last three digits to your ESP32's assigned 3 digit code
TCP_PORT = 5005 # Keep this on port 5005.
TIMEOUT_S = 5 # Timeout is 5 seconds

# START: GSI DEFINED FUNCTIONS. DO NOT ALTER.
# Connect to ESP32 at IP and port. Return connected socket.
def wifi_setup():
    print(f"Connecting to ESP32 at {TCP_IP}:{TCP_PORT}")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(TIMEOUT_S)
    s.connect((TCP_IP, TCP_PORT))
    print("Successfully connected to ESP32.")

    return s

def recv_line(sock):
    data = b""
    while True:
        chunk = sock.recv(1)
        if not chunk or chunk == b"\n":
            break
        data += chunk
    return data.decode().strip()

def encode_nums(n1, n2):
    return (f"{n1},{n2}\n").encode('utf-8')

# END: END OF GSI DEFINED FUNCTIONS. DO NOT ALTER.

def compute(sock):
    while True:
        # TODO completed: Read the two integers from the terminal.
        n1 = int(input("Enter the first integer: "))
        n2 = int(input("Enter the second integer: "))

        # TODO completed: Encode both integers as a newline-terminated message.
        data = encode_nums(n1, n2)

        # Send the data string over to the ESP32 over previously created socket
        sock.sendall(data)

        # TODO completed: Receive and print the ESP32's response.
        result = recv_line(sock)
        print(f"Sum: {result}")
        time.sleep(0.1)

if __name__ == "__main__":
    esp32_sock = wifi_setup()
    compute(esp32_sock)
