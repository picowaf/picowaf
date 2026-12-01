FROM debian:13

RUN apt update && apt install -y curl

# Install nginx with nginx-js and ACME
RUN curl -q --proto '=https' --tlsv1.2 -fsSL https://raw.githubusercontent.com/nginx/nginx-demos/main/nginx/get-nginx-org/nginx.sh |  sh -s -- --stable --module njs --module acme

EXPOSE 80 443
CMD ["nginx", "-g", "daemon off;"]
