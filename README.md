Scripts: Grynn's misc. sysadmin scripts
====

## Layout

./ubuntu: scripts that are specific to Ubuntu (or Debian)  
./local: sub-module that is not pushed to github, may contain private tokens  
./dropbox/upload: Dropbox Uploader (sub-module)  
./otp: forwards OTPs from SMS and email to WhatsApp for a short window: government portals (MCA, GST, Income Tax, Aadhaar, plus GST and Income Tax filing/payment confirmations) by default, HDFC and ICICI bank OTPs when picked; `make install`, then `otp` (fzf pickers) or `otp --help`; `make test` runs the unit tests

## Cloning 

    git clone https://github.com/grynn/scripts
    git submodule update --init   #Only required if you need dropbox/uploader
