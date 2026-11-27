FROM ubuntu:18.04

WORKDIR /app

COPY farsite4P /app/farsite4P
COPY 02-Folgoso_de_Courel /app/02-Folgoso_de_Courel

COPY libs/libncurses.so.5 /usr/lib/x86_64-linux-gnu/libncurses.so.5
COPY libs/libtinfo.so.5 /usr/lib/x86_64-linux-gnu/libtinfo.so.5
COPY libs/libgomp.so.1 /usr/lib/x86_64-linux-gnu/libgomp.so.1

VOLUME ["/app/Output"]

RUN chmod +x /app/farsite4P && ldconfig

ENTRYPOINT ["/app/farsite4P"]
