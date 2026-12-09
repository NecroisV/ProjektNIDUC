from channels.gilbert_elliott import GilbertElliott

channel = GilbertElliott(
    error_good=0.0001,
    error_bad=0.1,
    p=0.7,
    r=0.7
)

data = b"ABCDEFGHIJK"

received = channel.send_data(data)

print("Przed:", data)
print("Po:", received)

print("Bity przed:")
print(" ".join(f"{byte:08b}" for byte in data))

print("Bity po:")
print(" ".join(f"{byte:08b}" for byte in received))

print("Aktualny stan kanału:", channel.state)