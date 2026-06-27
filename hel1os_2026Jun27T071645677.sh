#! /bin/bash
#Sample bash script to automate data download via PRADAN. 
#Windows users may install wget.exe and write a batch script in the same lines.
#Prequisites: Login to Pradan in your browser, select data of your interest and download script for the session
#Caution: There are session download limits, request rate limit and session timeouts in place, etc.
#	Violations may lead to blocking. Use script to ease the manual data download efforts but do not load the server.

cookies="FGTServer=03DE191863F4388C06A7AAAF7E0136FBD15060DF21FA637D82A675307CD5BF28BF8658CAFD950178CB994D;primefaces.download=null;FGTServer=03DE191863F4388C06A7AAAF7E0136FBD15060DF21FA637D82A675307CD5BF28BF8658CAFD950178CB994D;JSESSIONID=7ea3817c08b62ede99aea7935971;FGTServer=03DE191863F4388C06A7AAAF7E0136FBD15060DF21FA637D82A675307CD5BF28BF8658CAFD950178CB994D;OAuth_Token_Request_State=38b0e7ac-3734-46de-9939-3f33d35cb621;JSESSIONID=7ed4334c5797bd2d3bc71773ddef;"
urlPrefix="https://pradan1.issdc.gov.in"
#proxyOptions are required if your organization uses proxy to connect to Internet.
#proxyOptions="-e use_proxy=yes -e https_proxy=127.0.0.1:8080"
proxyOptions=""

#keepalive for 1 day max
counter=144;while [ $counter -gt 0 ]; do sleep 10m; wget $proxyOptions -N --content-disposition --tries=1 --no-cookies --header "Cookie: $cookies" $urlPrefix"/al1/protected/payload.xhtml"; counter=$(($counter-1)); done &
bdpid=$!

dataFilePaths=("/al1/protected/downloadData/hel1os/level1/2024/06/28/N00_0000/HLS_20240628_161235_28040sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/28/N00_0000/HLS_20240628_120004_15137sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/28/N00_0000/HLS_20240628_012537_38051sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/28/N00_0000/HLS_20240628_000007_5113sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/27/N00_0000/HLS_20240627_161258_28012sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/27/N00_0000/HLS_20240627_115952_15173sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/27/N00_0000/HLS_20240626_235954_5147sec_lev1_V211.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/28/N00_0000/HLS_20240628_120004_43191sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/27/N00_0000/HLS_20240627_115952_43198sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/27/N00_0000/HLS_20240627_012556_38034sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/26/N00_0000/HLS_20240626_112959_44995sec_lev1_V211.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/25/N00_0000/HLS_20240625_161249_28020sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/25/N00_0000/HLS_20240625_012549_38041sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/24/N00_0000/HLS_20240624_161205_28063sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/24/N00_0000/HLS_20240624_115954_15118sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/24/N00_0000/HLS_20240624_012528_38058sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/24/N00_0000/HLS_20240624_000006_5107sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/27/N00_0000/HLS_20240626_235954_43196sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/26/N00_0000/HLS_20240626_000006_43180sec_lev1_V111.zip?hel1os" "/al1/protected/downloadData/hel1os/level1/2024/06/25/N00_0000/HLS_20240625_120005_43184sec_lev1_V111.zip?hel1os" )

i=0;
for file in ${dataFilePaths[@]}
do 
	echo $file; 
	i=$(($i+1));
	wget $proxyOptions -x --max-redirect=0 --content-disposition --tries=1 --no-cookies --header "Cookie: $cookies" $urlPrefix$file;
	if [ $? -ne 0 ]; then
		echo "Error: Limits reached or session expired, terminating without downloading file $i: $file. You may login again later to download script for the new session and resume downloads." 
		kill -9 $bdpid
		exit -1;
	fi
done
echo "Your downloads($i) are complete."

kill -9 $bdpid

