
#!/bin/sh

sh ./port_forward_minio_svc.sh &
sh ./port_forward_fastapi.sh &
sh ./port_forward_hatchet_engine.sh &
sh ./port_forward_hatchet_proxy.sh &
sh ./port_forward_minio_console.sh &
sh ./port_forward_udpipe2.sh &
sh ./port_forward_mongodb.sh &
sh ./port_forward_mongo_express.sh &
sh ./port_forward_postgres.sh &
