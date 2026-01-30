module cdc_violation(
    input clk1,
    input clk2,
    input data_in,
    output reg data_out
);
    reg signal_clk1;
    
    always @(posedge clk1) begin
        signal_clk1 <= data_in;
    end
    
    always @(posedge clk2) begin
        data_out <= signal_clk1;  // CDC violation - no synchronizer
    end
endmodule
