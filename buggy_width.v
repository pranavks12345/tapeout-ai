module test_width;
    wire [7:0] big_data;
    wire [3:0] small_data;
    
    assign small_data = big_data;  // Error: 8 bits into 4 bits
endmodule
