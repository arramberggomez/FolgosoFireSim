FROM ubuntu:18.04

COPY 02-Folgoso_de_Courel/farsite4P /usr/local/bin/farsite4P
COPY 02-Folgoso_de_Courel/libs/libgomp.so.1 /usr/lib/x86_64-linux-gnu/libgomp.so.1
COPY 02-Folgoso_de_Courel/libs/libncurses.so.5 /usr/lib/x86_64-linux-gnu/libncurses.so.5
COPY 02-Folgoso_de_Courel/libs/libtinfo.so.5 /usr/lib/x86_64-linux-gnu/libtinfo.so.5

RUN chmod +x /usr/local/bin/farsite4P && ldconfig

WORKDIR /workspace
ENTRYPOINT ["/usr/local/bin/farsite4P"]
