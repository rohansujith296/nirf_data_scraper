#Python program to scrape website 
#and save quotes from website
import requests
from bs4 import BeautifulSoup
import csv
import streamlit as st
   
URL = "https://www.nirfindia.org/Rankings/2024/EngineeringRanking.html"
r = requests.get(URL)
   
soup = BeautifulSoup(r.content, 'html5lib')

st.write(soup.prettify())